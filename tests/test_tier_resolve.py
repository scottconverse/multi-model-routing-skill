# SPDX-License-Identifier: MIT
"""Tests for scripts/tier_resolve.py -- the four-tier resolver, offline.

Every check here runs against committed FIXTURES captured from one real machine
on 2026-09-23 (tests/fixtures/), so the suite needs neither Ollama nor LM Studio
to be up and never touches the network. Two of the checks DO run a real smoke
call, but against a mock server on 127.0.0.1 through the shipped
scripts/call_local.sh -- the same shape tests/test_call_local.py uses.

Why the resolver gets its own suite: it is the one piece that decides which
meter a node spends and which machine sees the bytes, and every failure mode it
has is silent. A tier that falls through to a cheaper backend looks exactly like
a tier that worked. Tests/test_tier_resolve.py exists to make each of those
failures loud here instead of on Scott's bill.

The captures, all verbatim, all from this machine, all LF:
    claude-help.txt              `claude --help` stdout (the --model alias text)
    codex-models-list.txt        `bash scripts/codex_models.sh --list` stdout
    ollama-tags.json             GET http://[::1]:11434/api/tags  (20 entries)
    lmstudio-models.json         GET http://127.0.0.1:1234/v1/models (14 entries)
and two DERIVED ones, each carrying a "_note" key saying how:
    ollama-tags-local-only.json    3 entries, no remote_host, two still NAMED
                                   ':cloud' -- zero cloud models, and the name
                                   trap in one fixture
    ollama-tags-unnamed-cloud.json 1 entry with remote_host and no 'cloud' in
                                   its name -- the reverse trap

Run: python3 tests/test_tier_resolve.py
"""
import ast
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bash_for_tests import find_bash  # noqa: E402  (path set just above)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "tier_resolve.py"
FIX = ROOT / "tests" / "fixtures"

sys.path.insert(0, str(ROOT / "scripts"))

# A suite whose subject is missing must say so in one readable line. Without
# this, the first check that reads the file raises a traceback from pathlib,
# which reads like a broken test rather than a missing script -- and a red run
# nobody can read is a red run nobody trusts.
if not SCRIPT.exists():
    print(f"  FAIL the script under test is missing: {SCRIPT}")
    print(f"FAIL: 1/1 - nothing was checked, because {SCRIPT.name} does not "
          f"exist. A check that could not run is not a pass.")
    sys.exit(1)

results = []
skipped = []


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    print(f"  {'ok  ' if cond else 'FAIL'} {name}"
          + (f"  - {detail}" if detail and not cond else ""))


def skip(name, why):
    """A check that could not run still gets a line. Never a bare pass."""
    skipped.append(name)
    print(f"  SKIP {name} - {why}")


# The per-machine exclude list is pinned here, BEFORE env() can be used, and for
# the same reason every other source above is a fixture: the resolver's default
# path for it is the DEVELOPER's own references/local-excludes, and a suite that
# read that would be measuring one machine -- which is exactly what this file's
# contents are. Empty on purpose, so nothing is excluded unless a check says so
# with env(TIER_LOCAL_EXCLUDES=...).
PINNED_EXCLUDES = (pathlib.Path(tempfile.mkdtemp(prefix="tier_resolve_pin_"))
                   / "local-excludes")
PINNED_EXCLUDES.write_text("# pinned by the suite: no pattern, nothing excluded\n",
                           encoding="utf-8")


def env(**over):
    """The test environment: every fixture pinned, nothing live.

    TIER_/WORKFLOW_TIER_ are stripped first, so a variable set in the developer's
    own shell (or by a previous check) cannot decide what this suite measures.
    TIER_LMSTUDIO_BASE points at a port nothing is listening on: the LM Studio
    tier is discovery-only by design, and if a change ever made the resolver call
    it, this suite must fail rather than load a model on the real engine
    (PROJECT-BRIEF rule 7).
    """
    e = dict(os.environ)
    for key in [k for k in e if k.startswith("TIER_") or k.startswith("WORKFLOW_TIER_")]:
        del e[key]
    e.update({
        "TIER_FIXTURE_CLAUDE_HELP": str(FIX / "claude-help.txt"),
        "TIER_FIXTURE_CODEX_LIST": str(FIX / "codex-models-list.txt"),
        "TIER_FIXTURE_OLLAMA_TAGS": str(FIX / "ollama-tags.json"),
        "TIER_FIXTURE_LMSTUDIO_MODELS": str(FIX / "lmstudio-models.json"),
        "TIER_LMSTUDIO_BASE": "http://127.0.0.1:19999",
        "TIER_LOCAL_EXCLUDES": str(PINNED_EXCLUDES),
    })
    e.update(over)
    return e


def cli(tier, *, as_json=True, smoke=False, paid=False, environ=None, timeout=180):
    """Run the resolver as its own process, with smoke OFF unless asked for.

    Off by default on purpose: a check that forgot the flag would otherwise
    spend Scott's Ollama credit or, worse, bill a subscription. The two checks
    that exercise smoke pass smoke=True AND a TIER_OLLAMA_BASE pointing at the
    mock server below.
    """
    args = [sys.executable, str(SCRIPT), "--tier", tier]
    if as_json:
        args.append("--json")
    if not smoke:
        args.append("--no-smoke")
    if paid:
        args.append("--smoke-paid")
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, cwd=str(ROOT),
                          env=environ if environ is not None else env())


def js(tier, **kw):
    """Run and parse. A non-JSON stdout is a failure of --json, loudly."""
    p = cli(tier, **kw)
    try:
        return p, json.loads(p.stdout)
    except json.JSONDecodeError as e:
        check(f"--json prints JSON for --tier {tier}", False,
              f"exit {p.returncode}: {e}; stdout[:200]={p.stdout[:200]!r}")
        raise SystemExit(1)


# --- 1. the shipped file, and the contract it claims ------------------------
# stdlib only is a promise the skill's own docs make (its scripts run on a bare
# python3, and the merged tree's scaffolder is stdlib-only by contract). An
# import that is not in the standard library is a hidden dependency -- checked
# from the parse tree, so it cannot be missed by a rename or a conditional.
src = SCRIPT.read_text(encoding="utf-8")
imported = set()
for node in ast.walk(ast.parse(src)):
    if isinstance(node, ast.Import):
        imported |= {a.name.split(".")[0] for a in node.names}
    elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        imported.add(node.module.split(".")[0])
non_stdlib = sorted(m for m in imported
                    if m not in sys.stdlib_module_names and m != "__future__")
check("tier_resolve.py imports nothing outside the standard library",
      bool(imported) and not non_stdlib, f"non-stdlib: {non_stdlib}")

# --- 2. --help is complete, the same discipline codex_models.sh is held to --
# A flag the parser accepts and --help does not mention is a flag nobody can
# find. The flag list is read out of the parser block in this file's own source
# rather than hand-kept here.
def help_run():
    return subprocess.run([sys.executable, str(SCRIPT), "--help"],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=60, cwd=str(ROOT), env=env())


check("--help exits 0", help_run().returncode == 0)
help_out = help_run().stdout
parser_src = src.split("def _parse_args", 1)[-1].split("return ap.parse_args", 1)[0]
accepted = sorted({tok for tok in re.findall(r'add_argument\(\s*"(--[a-z-]+)"', parser_src)})
check("the parser's flags were found by reading it, not by listing them here",
      len(accepted) >= 4, f"accepted={accepted}")
missing_from_help = [f for f in accepted if f not in help_out]
check("--help documents every flag the parser accepts", not missing_from_help,
      f"accepted={accepted} missing={missing_from_help}")
for wanted in ("WORKFLOW_TIER_", "TIER_FIXTURE_"):
    check(f"--help names the {wanted}* environment variables it honours",
          wanted in help_out)

# --- 3. the four tiers, resolved from the fixtures --------------------------
p, doc = js("all")
check("--tier all exits 0 when every tier resolves", p.returncode == 0,
      f"exit {p.returncode}: {p.stdout[:200]}")
check("--json writes JSON and nothing else to stdout",
      p.stdout.strip().startswith("{") and json.loads(p.stdout) == doc)
check("every one of the five tiers is present",
      sorted(doc["tiers"]) == ["cloud", "implementer", "local", "planner", "worker"],
      f"{sorted(doc['tiers'])}")
empty_why = [t for t, r in doc["tiers"].items() if not (r.get("why") or "").strip()]
check("every tier carries a why, including the resolved ones", not empty_why,
      f"no why: {empty_why}")
unresolved = [t for t, r in doc["tiers"].items()
              if not r.get("model") or not r.get("backend")]
check("all five tiers resolve a backend and a model on this machine's fixtures",
      not unresolved, f"unresolved: {unresolved}")
check("the fixture sources are reported as fixtures, not as live probes",
      all(r.get("source") == "fixture" for r in doc["tiers"].values()),
      str({t: r.get("source") for t, r in doc["tiers"].items()}))

# --- 4. planner and worker pick by ROLE, from what the CLIs actually offer ---
planner, worker = doc["tiers"]["planner"], doc["tiers"]["worker"]
check("planner resolves to Claude opus: the shipped preference file orders it first",
      planner["backend"] == "claude" and planner["model"] == "opus",
      f"{planner['backend']}/{planner['model']}")
check("worker resolves to Claude haiku: the shipped preference file's measured pick",
      worker["backend"] == "claude" and worker["model"] == "haiku",
      f"{worker['backend']}/{worker['model']}")
check("the capability tiers do not resolve to the same model",
      len({planner["model"], doc["tiers"]["implementer"]["model"], worker["model"]}) == 3)

# With NO preference file entries the roles' own order decides, which is what the
# role-order checks below are about (a preference would otherwise reorder them).
NO_PREFS_PATH = pathlib.Path(tempfile.mkdtemp(prefix="tier_resolve_nopref_")) / "none.json"
NO_PREFS_PATH.write_text(json.dumps({"as_of": "2026-10-24", "preferences": {}}),
                         encoding="utf-8")
p, doc_np = js("all", environ=env(TIER_PREFERENCES=str(NO_PREFS_PATH)))
planner_np, worker_np = doc_np["tiers"]["planner"], doc_np["tiers"]["worker"]
check("with no preferences, planner is the role's first name the CLI offers: fable",
      planner_np["model"] == "fable", planner_np["model"])
check("with no preferences, worker is the role's first name the CLI offers: sonnet",
      worker_np["model"] == "sonnet", worker_np["model"])

# Codex is the second source for both capability tiers, and its names are matched
# the same way: the role word is the slug's LAST SEGMENT, so `gpt-5.6-sol` is a
# match for the role "sol" without this file naming the version. To reach Codex
# at all, Claude has to be unavailable -- so this is also the check that a failed
# source is recorded and the tier moves to its own second source, and not to
# another tier.
codex_offered = [ln.split()[0] for ln in
                 (FIX / "codex-models-list.txt").read_text(encoding="utf-8").splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
check("the codex fixture is the real listing, read not remembered",
      len(codex_offered) >= 5, str(codex_offered))


def tmp_fixture(name, text):
    """A fixture written at run time, for the shapes this machine cannot show.

    In the OS temp directory, never in the tree: a check that needs a different
    vendor listing must not leave a file that could be mistaken for a capture.
    """
    path = pathlib.Path(tempfile.mkdtemp(prefix="tier_resolve_")) / name
    path.write_text(text, encoding="utf-8", newline="\n")
    return str(path)


no_claude = env(TIER_FIXTURE_CLAUDE_HELP=tmp_fixture("no-models-help.txt",
                                                    "Usage: claude [options]\n"))
p, doc_cx = js("all", environ=no_claude)
pl_c, wo_c = doc_cx["tiers"]["planner"], doc_cx["tiers"]["worker"]
check("with Claude unavailable, planner resolves Codex -- its own second source",
      pl_c["backend"] == "codex" and pl_c["model"] == codex_offered[0],
      f"{pl_c['backend']}/{pl_c['model']} (Codex lists {codex_offered})")
check("...and the dead Claude source is a rejected candidate in the record, not"
      " a silent absence",
      any(c["verdict"] == "rejected" and "claude" in c["target"]
          for c in pl_c["candidates"]),
      str([(c["target"], c["verdict"]) for c in pl_c["candidates"]]))
first_sol = next(s_ for s_ in codex_offered if s_.rsplit("-", 1)[-1] == "sol")
check("worker's Codex candidates are the slugs its role names, by last segment",
      wo_c["backend"] == "codex" and wo_c["model"] == first_sol,
      f"{wo_c['backend']}/{wo_c['model']}")
check("...and a Codex slug the role did NOT ask for (gpt-6-astra) is not a"
      " candidate for it",
      not [c for c in wo_c["candidates"]
           if c.get("model") == "gpt-6-astra" and c["verdict"] == "candidate"],
      str([(c["target"], c["verdict"]) for c in wo_c["candidates"]]))

# The why-unproven half of the step_shell pattern, and the difference between
# "this CLI does not have it" and "this CLI's help text does not mention it".
# `claude --help` is a list of EXAMPLES, not an inventory: haiku is a real,
# working Claude model that this help text never names. The resolver used to
# reject it for that -- an absence claim from an instrument that cannot see the
# thing it was calling absent. Help text may ADD a candidate; it may never
# REJECT a role name. With no smoke reply an unlisted role name is UNPROVEN.
worker = worker_np      # the role-order checks below read the no-preference record
haiku = [c for c in worker["candidates"] if "haiku" in c.get("target", "")]
check("a role hint the CLI's help text does not list is NOT rejected",
      haiku and haiku[0]["verdict"] != "rejected",
      f"candidates={[(c.get('target'), c.get('verdict')) for c in worker['candidates']]}")
check("...it stays eligible -- recorded as not tried (it lost to a winner), never"
      " as rejected", haiku and haiku[0]["verdict"] == "not tried",
      haiku[0]["verdict"] if haiku else "")
check("...and its why says the help text is examples, so silence proves nothing",
      haiku and "example" in haiku[0]["why"].lower(), haiku[0]["why"] if haiku else "")
check("the worker tier still resolves the role name the CLI does name first",
      worker["model"] == "sonnet", worker["model"])

# The other direction, on a help text that lists only the role's SECOND choice:
# the unlisted first choice is still tried (in role order), and because nothing
# in the CLI's own listing names it, the record calls that evidence `unproven`
# -- not `listing`, which would be the vendor's word for a name it never said.
only_opus = env(TIER_FIXTURE_CLAUDE_HELP=tmp_fixture(
    "opus-only-help.txt",
    "Usage: claude [options]\n  --model <model>   Model for the current session."
    " Provide an alias for the latest model (e.g. 'opus') or a model's full name"
    " (e.g. 'claude-opus-5').\n"))
only_opus["TIER_PREFERENCES"] = str(NO_PREFS_PATH)
p, doc_op = js("planner", smoke=True, environ=only_opus)
pl_op = doc_op["tiers"]["planner"]
check("a role name the help text omits is still tried, in role order, ahead of"
      " one it does name",
      pl_op["backend"] == "claude" and pl_op["model"] == "fable",
      f"{pl_op['backend']}/{pl_op['model']}")
check("...and the record calls that evidence unproven, never `listing` -- no"
      " vendor listing named it",
      pl_op["evidence"] == "unproven" and pl_op["proved"] is False
      and "unproven" in pl_op["why"],
      f"evidence={pl_op['evidence']!r} proved={pl_op['proved']}")

planner = planner_np
not_tried = [c for c in planner["candidates"] if c.get("verdict") == "not tried"]
check("with Claude resolved, every later candidate is listed as not tried",
      len(not_tried) >= 2 and any("codex" in c["target"] for c in not_tried),
      f"candidates={[(c.get('target'), c.get('verdict')) for c in planner['candidates']]}")
check("a name the CLI offers but this tier's role did not ask for is REJECTED,"
      " not quietly tried as a fallback",
      [c for c in planner["candidates"]
       if c.get("model") == "sonnet" and c.get("verdict") == "rejected"],
      f"candidates={[(c.get('target'), c.get('verdict')) for c in planner['candidates']]}")

# --- 5. cloud: chosen from the daemon's inventory, told apart by remote_host -
cloud = doc["tiers"]["cloud"]
real = json.loads((FIX / "ollama-tags.json").read_text(encoding="utf-8"))
cloud_names = {m["name"] for m in real["models"] if m.get("remote_host")}
by_name = {m["name"]: m for m in real["models"]}
check("cloud resolves to a model the daemon's own inventory marks remote",
      cloud["model"] in cloud_names, f"picked {cloud['model']!r}")
check("cloud resolves through the openai-compat backend, on the Ollama endpoint",
      cloud["backend"] == "openai-compat"
      and cloud["endpoint"] == "http://127.0.0.1:11434",
      f"{cloud['backend']} {cloud['endpoint']}")
check("cloud is metered as Ollama credit, not as free local",
      cloud["meter"] == "ollama-credit", cloud["meter"])
check("the cloud record carries the price key U6 will join on (remote_model)",
      cloud["price_key"] == by_name[cloud["model"]].get("remote_model"),
      f"{cloud['price_key']!r} vs {by_name[cloud['model']].get('remote_model')!r}")
check("the model sent to the daemon is the served name, not the remote_model",
      cloud["model"] != cloud["price_key"] or ":" not in cloud["price_key"],
      f"{cloud['model']} / {cloud['price_key']}")

# --- 5b. the default is a PREFERENCE with a source, not a list position ------
# docs/evidence/ollama-cloud-coding-2026-09-23.md measured 15 Ollama Cloud models
# as coding agents on 7 real bugs
# (2026-09-23): gpt-oss:20b fixed 2, deepseek-v4.1-flash fixed all 7 at the
# lowest cost of any model that did. The resolver picked gpt-oss:20b anyway --
# "smallest published parameter count" is a metadata rule, and metadata is not
# fitness. What decides now is a shipped, dated, editable file: per tier, an
# ORDERED list of preferred names, each with its source. Discovery still decides
# what EXISTS; the file only orders what exists.
PREF_PATH = ROOT / "references" / "tier-preferences.json"
# The measurement those entries cite. It used to be a path in the session that ran
# the test -- named by the shipped file, absent from this repository, and so
# unreadable by anyone who installed the skill. A preference whose source cannot be
# opened is a preference with no source, so the copy travels with the claim and the
# checks below assert the citations resolve to it rather than to a string.
EVIDENCE_PATH = ROOT / "docs" / "evidence" / "ollama-cloud-coding-2026-09-23.md"
check("the run the shipped cloud preferences cite ships with them",
      EVIDENCE_PATH.is_file(), str(EVIDENCE_PATH))
check("a preference file ships with the resolver", PREF_PATH.is_file(), str(PREF_PATH))
prefs_doc = {}
if PREF_PATH.is_file():
    try:
        prefs_doc = json.loads(PREF_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        check("the shipped preference file is valid JSON", False, str(e))
prefs_by_tier = prefs_doc.get("preferences") or {}
check("the preference file carries an as-of date",
      bool(re.match(r"\d{4}-\d{2}-\d{2}", str(prefs_doc.get("as_of", "")))),
      str(prefs_doc.get("as_of")))
bad_entries = [f"{t}:{e}" for t, items in prefs_by_tier.items() for e in (items or [])
               if not (isinstance(e, dict) and e.get("name") and e.get("source")
                       and e.get("date"))]
check("every preference entry carries a name, a source and a date", not bad_entries,
      str(bad_entries))
cloud_prefs = [e.get("name") for e in (prefs_by_tier.get("cloud") or [])]
check("the shipped cloud list is seeded from the measured run, Scott's picks first",
      cloud_prefs[:2] == ["deepseek-v4.1-flash", "glm-5.3"], str(cloud_prefs))
check("...and it is sourced, not remembered -- the entries name the run and the date,"
      " and the file they name is the copy that ships",
      all(EVIDENCE_PATH.name in (e.get("source") or "") and e.get("date") == "2026-09-23"
          for e in (prefs_by_tier.get("cloud") or []))
      and EVIDENCE_PATH.name in str((prefs_doc.get("_measured_run") or {}).get("file", "")),
      str([(e.get("name"), e.get("date")) for e in (prefs_by_tier.get("cloud") or [])]))
check("the shipped local list is EMPTY -- a local pick is machine-specific, and the"
      " file says so",
      (prefs_by_tier.get("local") or []) == []
      and "machine" in str((prefs_doc.get("notes") or {}).get("local", "")).lower(),
      str(prefs_by_tier.get("local")))
check("cloud resolves to the preference file's first available name, not to the"
      " smallest parameter count",
      cloud["model"] == "deepseek-v4.1-flash:cloud",
      f"{cloud['model']} (preference order: {cloud_prefs})")
check("...and the why names that file and the source of the claim",
      "tier-preferences.json" in cloud["why"] and EVIDENCE_PATH.name in cloud["why"],
      cloud["why"])
check("...and the candidate that won is the one the file names first",
      [c["model"] for c in cloud.get("candidates", []) if c.get("verdict") == "resolved"]
      == ["deepseek-v4.1-flash:cloud"],
      str([(c.get("model"), c.get("verdict")) for c in cloud.get("candidates", [])][:3]))


def prefs_file(name, doc):
    """A preference file built at run time, in the OS temp dir, never in the tree."""
    return tmp_fixture(name, json.dumps(doc))


# A preferred name that this machine does not have must be SKIPPED -- it is an
# order, not an inventory -- and the reason the default won must be written down.
absent = prefs_file("absent.json", {"as_of": "2026-09-23", "preferences": {"cloud": [
    {"name": "a-model-this-machine-does-not-have", "source": "test fixture",
     "date": "2026-09-23"}]}})
p, doc_abs = js("cloud", environ=env(TIER_PREFERENCES=absent))
ab = doc_abs["tiers"]["cloud"]
check("a preferred name the machine does not have is skipped, not an error",
      ab["model"] == "gpt-oss:20b-cloud", ab["model"])
check("...and the why says no preferred name applied, and names the rule that did",
      "no preferred name applied" in ab["why"]
      and "smallest published parameter count" in ab["why"], ab["why"])

# A preference that IS available outranks the metadata rule, even when the
# metadata rule would have rejected it on size.
moved = prefs_file("moved.json", {"as_of": "2026-09-23", "preferences": {"cloud": [
    {"name": "gemma4:31b-cloud", "source": "test fixture", "date": "2026-09-23"}]}})
p, doc_mv = js("cloud", environ=env(TIER_PREFERENCES=moved))
check("a preference moves a model the metadata rule ranked lower to the front",
      doc_mv["tiers"]["cloud"]["model"] == "gemma4:31b-cloud",
      doc_mv["tiers"]["cloud"]["model"])
check("...and the why names the preferred name and where the claim came from",
      "gemma4:31b-cloud" in doc_mv["tiers"]["cloud"]["why"]
      and "test fixture" in doc_mv["tiers"]["cloud"]["why"],
      doc_mv["tiers"]["cloud"]["why"])

# A broken preference file must not silently become "no preferences": it falls
# back, loudly, and the record names the file that could not be read.
corrupt = tmp_fixture("corrupt.json", "{this is not json")
p, doc_bad = js("cloud", environ=env(TIER_PREFERENCES=corrupt))
check("an unparseable preference file falls back to the metadata rule instead of"
      " crashing", doc_bad["tiers"]["cloud"]["model"] == "gpt-oss:20b-cloud",
      doc_bad["tiers"]["cloud"]["model"])
check("...and the record names the file and says it could not be used",
      pathlib.Path(corrupt).name in doc_bad["tiers"]["cloud"]["why"]
      and "could not be used" in doc_bad["tiers"]["cloud"]["why"]
      and "not valid JSON" in doc_bad["tiers"]["cloud"]["why"],
      doc_bad["tiers"]["cloud"]["why"])

# --- 6. local: the larger inventory wins, and an embedding model is refused --
local = doc["tiers"]["local"]
lm_ids = [d["id"] for d in json.loads(
    (FIX / "lmstudio-models.json").read_text(encoding="utf-8"))["data"]]
lm_usable = [i for i in lm_ids if "embed" not in i.lower()]
check("local resolves to LM Studio, whose fixture inventory is the larger one",
      local["endpoint"] == "http://127.0.0.1:19999"
      and local["model"] == lm_usable[0],
      f"{local['endpoint']} {local['model']} (LM Studio offers {len(lm_usable)} "
      f"usable ids, its first being {lm_usable[0]!r}; the Ollama fixture on this "
      f"machine is 100% cloud, so that engine has no local half at all)")
check("the resolver did not need a model loaded to pick one -- LM Studio was"
      " never called", local["evidence"] in ("listing", "smoke-off")
      and local["proved"] is False, f"{local['evidence']} proved={local['proved']}")
check("the local tier reports this machine's empty Ollama-local half rather than"
      " hiding it",
      any("remote_host" in n for n in local.get("notes", [])),
      str(local.get("notes"))[:250])
check("local is metered as free local, never as credit", local["meter"] == "free-local",
      local["meter"])
embeds = [c for c in local["candidates"]
          if "embed" in c.get("target", "") and c.get("verdict") == "rejected"]
check("an embedding model in the local inventory is rejected, with a why",
      embeds and "embed" in embeds[0]["why"].lower(),
      str([c.get("target") for c in local["candidates"]]))
check("the local record names the engine whose inventory won, and its count",
      "lmstudio" in local["why"] or "lm studio" in local["why"].lower(), local["why"])

# --- 6b. a per-machine exclude list, and the models it must never offer ------
# One LM Studio instance on this machine serves both general-purpose models and
# another harness's PRIVATE profiles (they carry their own context settings, and
# loading one from outside that harness has caused an incident). The resolver
# must not offer them as local models -- and must not hide them either: the
# record has to name the file and the LINE that excluded each one, because a
# model that vanishes with no reason reads exactly like an engine that never had
# it. The list ships as an .example with no pattern in it, so the product knows
# no machine's model names.
EX_EXAMPLE = ROOT / "references" / "local-excludes.example"
check("the exclude-list template ships", EX_EXAMPLE.is_file(), str(EX_EXAMPLE))
check("...and it excludes nothing as shipped -- every line is a comment",
      EX_EXAMPLE.is_file()
      and not [ln for ln in EX_EXAMPLE.read_text(encoding="utf-8").splitlines()
               if ln.strip() and not ln.strip().startswith("#")],
      "a pattern in the template would be active on every machine that "
      "installs it")
check("...and the machine's own copy of it is git-ignored, never committed",
      "references/local-excludes" in (ROOT / ".gitignore").read_text(encoding="utf-8"))

# The fixture: this machine's shape, built where it cannot be mistaken for a
# capture -- a temp file naming the ids that must not be offered.
excl = tmp_fixture("local-excludes",
                   "# machine fixture\nhalo/*\ntext-embedding-*\n")
p, doc_ex = js("local", environ=env(TIER_LOCAL_EXCLUDES=excl))
ex = doc_ex["tiers"]["local"]
excluded = [c for c in ex["candidates"] if c["verdict"] == "rejected"
            and "excluded by" in c["why"]]
halo_ids = [i for i in lm_ids if i.startswith("halo/")]
check("every halo/* id in the local inventory is rejected, not offered",
      sorted(c["model"] for c in excluded if c["model"] in halo_ids) == sorted(halo_ids),
      f"excluded={[c['model'] for c in excluded]}; halo ids={halo_ids}")
check("...and each one names the excluded file AND the line that did it",
      all(f"{excl}:2" in c["why"] for c in excluded if c["model"] in halo_ids),
      str([c["why"][:90] for c in excluded])[:300])
check("...the line number is the pattern's own, not the first pattern's",
      all(":2 " in c["why"] for c in excluded if c["model"] in halo_ids),
      str([c["why"][:90] for c in excluded]))
check("...and a second pattern on another line is reported with ITS line",
      all(f"{excl}:3" in c["why"] for c in excluded
          if c["model"].startswith("text-embedding")),
      str([(c["model"], c["why"][:90]) for c in excluded]))
check("an excluded model is REJECTED, never silently dropped -- every excluded"
      " id is still in the candidate list",
      all(any(c["model"] == i for c in ex["candidates"]) for i in halo_ids + [
          "text-embedding-nomic-embed-text-v1.5"]),
      str([c["model"] for c in ex["candidates"]]))
# "Usable" is what the engine is judged on, so an excluded model must not be
# what makes an engine look big. 14 ids, minus 4 halo profiles and the embedding
# model, is 9 -- counted here from the fixture, not from the code.
lm_usable_after = [i for i in lm_ids
                   if not i.startswith("halo/") and "embed" not in i.lower()]
win_row = next((c for c in ex["candidates"]
                if c["target"].split("/", 1)[-1] == ex["model"]), {})
check("...and the exclusion never counts toward the engine's usable total",
      f"listed {len(lm_usable_after)} usable model(s)" in win_row.get("why", ""),
      f"{len(lm_usable_after)} expected in: {win_row.get('why', '')[:200]}")
check("the local tier still resolves a model that is not excluded",
      ex["model"] and ex["model"] not in halo_ids
      and not ex["model"].startswith("text-embedding"), f"{ex['model']}")

# Order and exclusion are different questions on the same rows: the preference
# file orders what is left, and it cannot resurrect what the machine excluded.
p, doc_ex2 = js("local", environ=env(TIER_LOCAL_EXCLUDES=excl,
                                     TIER_PREFERENCES=prefs_file(
                                         "ordered.json", {"as_of": "2026-09-23",
                                                          "preferences": {"local": [
                                                              {"name": "halo/qwen3.8-27b", "source": "test fixture", "date": "2026-09-23"},
                                                              {"name": "qwen3.8-27b", "source": "test fixture", "date": "2026-09-23"}]}})))
ex2 = doc_ex2["tiers"]["local"]
check("a preference cannot resurrect an excluded model -- it orders what is left",
      ex2["model"] == "qwen3.8-27b", ex2["model"])
check("...and the excluded one is still in the record, with its reason, not as a"
      " silent gap",
      any(c["model"] == "halo/qwen3.8-27b" and "excluded by" in c["why"]
          for c in ex2["candidates"]),
      str([(c["model"], c["verdict"]) for c in ex2["candidates"]][:4]))
check("the record says how many exclude patterns were applied, and from where",
      any("exclude pattern(s) applied" in n and pathlib.Path(excl).name in n
          for n in ex.get("notes", [])), str(ex.get("notes"))[:300])

# No list at all is a different thing from a list that cannot be read, and both
# are stated in the record rather than guessed at.
p, doc_noex = js("local", environ=env(TIER_LOCAL_EXCLUDES=tmp_fixture(
    "empty-excludes", "# nothing here yet\n\n")))
check("an exclude list with no pattern in it says so -- nothing is excluded"
      " silently or by default",
      any("names no pattern" in n for n in doc_noex["tiers"]["local"].get("notes", [])),
      str(doc_noex["tiers"]["local"].get("notes"))[:200])
missing_path = tmp_fixture("gone", "# never written\n")
os.unlink(missing_path)
p = cli("local", environ=env(TIER_LOCAL_EXCLUDES=missing_path))
check("a TIER_LOCAL_EXCLUDES pointing at a file that cannot be read is a usage"
      " error, not a quiet 'nothing is excluded'",
      p.returncode == 2 and "cannot be read" in (p.stdout + p.stderr),
      f"exit {p.returncode}: {(p.stdout + p.stderr)[:150]}")
check("with the shipped file's empty local list, the why says the file lists none"
      " for this tier and names the rule that decided instead",
      "tier-preferences.json" in local["why"]
      and "no preferred name applied" in local["why"]
      and "order" in local["why"], local["why"])

# ...and the same file orders this tier too, per tier, when a machine's own copy
# names a model it actually serves. This is the machine-specific half: the
# shipped list is empty, the installed copy is yours to fill in.
loc_pref = prefs_file("local-pref.json", {"as_of": "2026-09-23", "preferences": {
    "local": [{"name": "qwen3.8-27b", "source": "test fixture", "date": "2026-09-23"}]}})
p, doc_lp = js("local", environ=env(TIER_PREFERENCES=loc_pref))
lp = doc_lp["tiers"]["local"]
check("a local preference picks that model when the machine serves it",
      lp["model"] == "qwen3.8-27b", f"{lp['model']} (id in fixture: {'qwen3.8-27b' in lm_ids})")
check("...and the why names the preferred name and the file it came from",
      "qwen3.8-27b" in lp["why"] and pathlib.Path(loc_pref).name in lp["why"],
      lp["why"])

# --- 7. an empty tier is a NAMED REFUSAL, never a fall-through ---------------
local_only = env(TIER_FIXTURE_OLLAMA_TAGS=str(FIX / "ollama-tags-local-only.json"))
p, doc2 = js("all", environ=local_only)
refusal = doc2["tiers"]["cloud"]
check("a fixture with zero cloud entries makes the cloud tier REFUSE",
      refusal.get("refused") is True and p.returncode == 1,
      f"refused={refusal.get('refused')} exit={p.returncode}")
check("the refusal does not fall through to another tier's model",
      not refusal.get("model") and not refusal.get("backend"),
      f"{refusal.get('backend')}/{refusal.get('model')}")
check("the cloud refusal names cloud", "cloud" in json.dumps(refusal),
      json.dumps(refusal)[:200])
check("the cloud refusal names the probe it tried",
      any("/api/tags" in s for s in refusal.get("probes", [])),
      str(refusal.get("probes")))
check("the cloud refusal says what was missing, with the count examined",
      "remote_host" in (refusal.get("missing") or "")
      and "3" in (refusal.get("missing") or ""),
      refusal.get("missing"))
check("the cloud refusal carries a one-line fix",
      "WORKFLOW_TIER_CLOUD" in (refusal.get("fix") or ""), refusal.get("fix"))
check("every tier but cloud still resolves in the same run -- one tier's"
      " refusal is not another's",
      all(doc2["tiers"][t].get("model") for t in ("planner", "worker", "local")),
      str({t: doc2["tiers"][t].get("model") for t in doc2["tiers"]}))

# The name is the weakest discriminator, and it is tested in both directions on
# fixtures built to break each one. First: two models NAMED ':cloud' whose daemon
# record has no remote_host are local models, and must be offered to the LOCAL
# tier -- a resolver keyed on the suffix would have sent them to the metered one.
local_only_models = [m["name"] for m in json.loads(
    (FIX / "ollama-tags-local-only.json").read_text(encoding="utf-8"))["models"]]
local2 = doc2["tiers"]["local"]
offered_local = {c.get("model") for c in local2["candidates"]}
check("the zero-cloud fixture really is what it claims: 3 entries, 0 remote_host",
      len(local_only_models) == 3, str(local_only_models))
check("a model NAMED ':cloud' with no remote_host is offered to the LOCAL tier",
      {"kimi-k2.6:cloud", "gpt-oss:20b-cloud"} <= offered_local,
      f"local candidates={sorted(x for x in offered_local if x)}")
check("...and the cloud tier considered no candidate at all, so the names"
      " decided nothing", refusal["candidates"] == [], str(refusal["candidates"]))
# ...and a remote model with no 'cloud' in its name must BE one.
p, doc3 = js("all", environ=env(TIER_FIXTURE_OLLAMA_TAGS=str(
    FIX / "ollama-tags-unnamed-cloud.json")))
check("a model with remote_host and NO 'cloud' in its name IS a cloud candidate",
      doc3["tiers"]["cloud"]["model"] == "quiet-remote:latest",
      f"{doc3['tiers']['cloud'].get('model')}")
check("...and it is metered as credit, not as free local -- the name would have"
      " got this backwards",
      doc3["tiers"]["cloud"]["meter"] == "ollama-credit",
      doc3["tiers"]["cloud"]["meter"])

# --- 8. the override is the only candidate when it is set -------------------
ov = env(WORKFLOW_TIER_PLANNER="backend=claude,model=opus")
p, doc4 = js("all", environ=ov)
pl = doc4["tiers"]["planner"]
check("WORKFLOW_TIER_PLANNER=backend=claude,model=opus resolves that target",
      pl["backend"] == "claude" and pl["model"] == "opus",
      f"{pl['backend']}/{pl['model']}")
check("the override is recorded as an override", pl.get("override") is True)
check("an override leaves exactly one candidate -- no fallback was built",
      len(pl["candidates"]) == 1, str(pl["candidates"]))
check("the other three tiers are untouched by a planner override",
      all(doc4["tiers"][t]["model"] for t in ("worker", "cloud", "local")))

bad = env(WORKFLOW_TIER_PLANNER="backend=claude,model=nothing-by-this-name")
p, doc5 = js("all", environ=bad)
pl2 = doc5["tiers"]["planner"]
check("an override that cannot be reached REFUSES rather than falling back",
      pl2.get("refused") is True and not pl2.get("model"), json.dumps(pl2)[:200])
check("that refusal names the override variable and the target",
      "WORKFLOW_TIER_PLANNER" in json.dumps(pl2) and "nothing-by-this-name"
      in json.dumps(pl2), json.dumps(pl2)[:200])
check("codex, which IS available, was not used -- the override was the only"
      " candidate", all(c.get("verdict") == "rejected" for c in pl2["candidates"])
      and len(pl2["candidates"]) == 1, str(pl2["candidates"]))

# A malformed override is a usage error naming what is wrong, not a guess.
for label, value, wanted in (
        ("a missing backend", "model=opus", "backend"),
        ("an unknown key", "backend=claude,model=opus,colour=blue", "colour"),
        ("openai-compat without an endpoint", "backend=openai-compat,model=x", "endpoint"),
        ("an empty value", "", "empty")):
    p = cli("planner", environ=env(WORKFLOW_TIER_PLANNER=value))
    check(f"{label} in an override is a usage error", p.returncode == 2
          and wanted in (p.stdout + p.stderr),
          f"exit {p.returncode}: {(p.stdout + p.stderr)[:150]}")
    check(f"{label} exits before probing anything -- no JSON was printed",
          "{" not in p.stdout, p.stdout[:120])

# An override naming an endpoint nobody recognises is honest about the meter
# instead of guessing one -- the whole point of resolving at all.
p, doc6 = js("all", environ=env(TIER_FIXTURE_OLLAMA_TAGS=str(
    FIX / "ollama-tags-unnamed-cloud.json"),
    WORKFLOW_TIER_CLOUD="backend=openai-compat,model=mystery-1,"
                        "endpoint=http://127.0.0.1:19998"))
cl = doc6["tiers"]["cloud"]
check("an override pointing at an unknown endpoint resolves with meter=unknown",
      cl["backend"] == "openai-compat" and cl["meter"] == "unknown", cl["meter"])
check("...and says the meter is unknown rather than calling it free",
      "meter" in json.dumps(cl) and cl["meter"] != "free-local")

# --- 9. smoke: off, exempt, and actually attempted --------------------------
p, doc7 = js("all", environ=local_only)
check("--no-smoke is reported as off, not as 'nothing to probe'",
      doc7["smoke"] == "off", doc7["smoke"])
check("with smoke off, no record claims to be proved",
      all(r.get("proved") is False for r in doc7["tiers"].values()),
      str({t: r.get("proved") for t, r in doc7["tiers"].items()}))
resolved7 = {t: r for t, r in doc7["tiers"].items() if not r.get("refused")}
check("a listing-only resolution says so in its evidence",
      all(r.get("evidence") in ("listing", "smoke-off")
          for r in resolved7.values()),
      str({t: r.get("evidence") for t, r in doc7["tiers"].items()}))
check("a refused tier claims no evidence class at all -- it resolved nothing,"
      " so there is no probe result to label",
      all(r.get("evidence") is None for r in doc7["tiers"].values()
          if r.get("refused")),
      str({t: r.get("evidence") for t, r in doc7["tiers"].items()}))

# Smoke ON, but nothing reachable to smoke: every tier here is either exempt by
# policy or has no candidate, so this run makes NO call at all. It is the
# policy check, and it is safe to run on any machine for exactly that reason.
p, doc8 = js("all", smoke=True, environ=local_only)
check("with smoke on, the paid backends are exempt and say why",
      doc8["tiers"]["planner"]["proved"] is False
      and "subscription" in doc8["tiers"]["planner"]["why"],
      doc8["tiers"]["planner"]["why"])
check("LM Studio is never smoke-called (rule 7: a call can load a model)",
      "rule 7" in json.dumps(doc8["tiers"]["local"]).lower()
      or "load a model" in json.dumps(doc8["tiers"]["local"]).lower(),
      json.dumps(doc8["tiers"]["local"])[:250])

# --- the real smoke path, through the shipped call_local.sh -----------------
# A mock OpenAI-compatible server on 127.0.0.1 answers the one-word probe, and
# the resolver reaches it exactly the way it would reach Ollama: via
# scripts/call_local.sh. Nothing here is Ollama's, and no model is loaded
# anywhere -- the reply is a fixed string.
BASH = find_bash("tier_resolve.py's smoke probe needs a POSIX bash to run "
                 "call_local.sh", probe=ROOT / "scripts")
SMOKE_CHECKS = (
    "a smoke reply of OK proves the candidate (proved=true)",
    "a reply that is not OK rejects the candidate, and the tier then refuses",
)


def smoke_server(port, reply):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("content-length", 0)))
            body = json.dumps({"choices": [{"message": {"content": reply}}],
                               "usage": {"prompt_tokens": 3, "completion_tokens": 1}})
            data = body.encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", port), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if BASH is None:
    for missed in SMOKE_CHECKS:
        skip(missed, "no bash found that can read this tree, so call_local.sh "
                     "cannot be run")
else:
    srv = smoke_server(18941, "OK")
    p, doc9 = js("cloud", smoke=True,
                 environ=env(TIER_OLLAMA_BASE="http://127.0.0.1:18941"))
    rec = doc9["tiers"]["cloud"]
    check(SMOKE_CHECKS[0], rec.get("proved") is True
          and rec.get("evidence") == "smoke-reply",
          f"proved={rec.get('proved')} evidence={rec.get('evidence')} "
          f"why={rec.get('why')!r}")
    check("a proved candidate names the smoke reply as its evidence in the why",
          "smoke" in rec["why"].lower(), rec["why"])
    srv.shutdown()

    srv = smoke_server(18942, "not the word")
    p, doc10 = js("cloud", smoke=True, environ=env(
        TIER_OLLAMA_BASE="http://127.0.0.1:18942",
        TIER_FIXTURE_OLLAMA_TAGS=str(FIX / "ollama-tags-unnamed-cloud.json")))
    rec = doc10["tiers"]["cloud"]
    check(SMOKE_CHECKS[1], rec.get("refused") is True and p.returncode == 1
          and "did not contain" in json.dumps(rec),
          f"refused={rec.get('refused')} why={json.dumps(rec)[:250]}")
    check("a smoke that WAS sent and failed is recorded as such, not as a listing",
          all(c.get("evidence") in ("smoke-failed", "smoke-off")
              for c in rec["candidates"]) and
          all(c.get("verdict") == "rejected" for c in rec["candidates"]),
          str([(c.get("evidence"), c.get("verdict")) for c in rec["candidates"]]))
    srv.shutdown()

# --- 10. a wrong --tier is a usage error naming the four --------------------
p = cli("plannner", environ=env())
check("an unknown --tier is a usage error (exit 2), not an empty result",
      p.returncode == 2, f"exit {p.returncode}")
check("...and it lists the four tiers it accepts",
      all(t in (p.stdout + p.stderr) for t in ("planner", "worker", "cloud", "local")),
      (p.stdout + p.stderr)[:200])

# --- 11. --help and the refusal text are readable without --json ------------
p = cli("cloud", as_json=False, environ=local_only)
check("text mode names the tier and says REFUSED", "cloud" in p.stdout
      and "REFUSED" in p.stdout, p.stdout[:200])
p = cli("cloud", as_json=False, environ=env())
check("text mode names the resolved target and the meter",
      "cloud -> openai-compat/deepseek-v4.1-flash:cloud" in p.stdout
      and "ollama-credit" in p.stdout, p.stdout[:300])

# --- 12. what it does not prove is written down, per record and per run -----
check("the run carries a written list of what it does not prove",
      isinstance(doc.get("not_proved"), list) and doc["not_proved"],
      str(doc.get("not_proved"))[:200])
check("that list names the un-smoked backends and the benchmark gap",
      "prove" in " ".join(doc["not_proved"]).lower()
      and "benchmark" in " ".join(doc["not_proved"]).lower(),
      str(doc["not_proved"])[:300])
check("each record repeats what its own resolution did not prove",
      all(r.get("not_proved") for r in doc["tiers"].values()),
      str({t: r.get("not_proved") for t, r in doc["tiers"].items()})[:250])


# --- 12b. the implementer tier, effort, and the Ollama address ---------------
impl = doc["tiers"]["implementer"]
check("implementer resolves to Claude sonnet, on the same Claude subscription meter"
      " and the same discovery source as planner",
      impl["backend"] == "claude" and impl["model"] == "sonnet"
      and impl["meter"] == "claude-usage" and impl["source"] == planner_np["source"] == "fixture",
      f"{impl['backend']}/{impl['model']} {impl['meter']} {impl['source']}")
check("implementer never reaches Codex: only Claude candidates, the rest rejected",
      not [c for c in impl["candidates"] if c["backend"] == "codex"]
      and any(c["verdict"] == "rejected" and c["model"] == "opus" for c in impl["candidates"]),
      str([(c["target"], c["verdict"]) for c in impl["candidates"]]))
p, doc_impl = js("implementer")
check("--tier implementer resolves on its own and exits 0",
      p.returncode == 0 and list(doc_impl["tiers"]) == ["implementer"], p.stdout[:150])
p = cli("implementer", as_json=False)
check("the human text of --tier implementer names the tier",
      p.returncode == 0 and p.stdout.splitlines()[2].startswith("implementer ->"),
      p.stdout[:200])
no_claude_impl = js("implementer", environ=no_claude)[1]["tiers"]["implementer"]
check("implementer with Claude unavailable refuses by name; it does not fall to Codex or another tier",
      no_claude_impl["refused"] and no_claude_impl["model"] is None
      and "implementer" in no_claude_impl["why"], str(no_claude_impl["why"])[:200])

# effort: carried from the preference entry to the record, null when unset
check("every shipped preference entry for the three Claude tiers and cloud carries an evidence tag",
      all(e.get("evidence") in ("measured", "advice")
          for t in ("planner", "implementer", "worker", "cloud")
          for e in (prefs_by_tier.get(t) or [])), str(prefs_by_tier)[:200])
check("the record for each chosen model carries its preference entry's effort",
      doc["tiers"]["planner"]["effort"] == "high"
      and impl["effort"] == "medium"
      and doc["tiers"]["worker"]["effort"] == "xhigh"
      and doc["tiers"]["cloud"]["effort"] == "low",
      str({t: r.get("effort") for t, r in doc["tiers"].items()}))
check("...null (not missing) when nothing sets one: local has no preference",
      "effort" in doc["tiers"]["local"] and doc["tiers"]["local"]["effort"] is None,
      str(doc["tiers"]["local"].get("effort", "<missing>")))
check("every candidate row carries an effort key too",
      all("effort" in c for r in doc["tiers"].values() for c in r["candidates"]))
ds_entry = (prefs_by_tier.get("cloud") or [{}])[0]
check("deepseek's low is sourced to the owner rule of 2026-10-19",
      ds_entry.get("effort") == "low" and "owner rule 2026-10-19" in ds_entry.get("source", ""),
      str(ds_entry))
check("the worker entry says medium is the unmeasured community default for non-code work",
      "medium" in prefs_by_tier["worker"][0]["source"]
      and "not measured" in prefs_by_tier["worker"][0]["source"].lower(),
      prefs_by_tier["worker"][0]["source"][:120])
check("the preference file documents the effort field in its own schema and notes",
      "effort" in (prefs_doc.get("_schema") or {}) and "effort" in (prefs_doc.get("notes") or {}))
check("every planner/implementer/worker entry is dated 2026-10-24 with a source",
      all(e.get("date") == "2026-10-24" and e.get("source")
          for t in ("planner", "implementer", "worker") for e in prefs_by_tier[t]))
eff_pref = prefs_file("effort.json", {"as_of": "2026-10-24", "preferences": {"cloud": [
    {"name": "gemma4:31b-cloud", "source": "t", "date": "2026-10-24", "effort": "xhigh"}]}})
eff_rec = js("cloud", environ=env(TIER_PREFERENCES=eff_pref))[1]["tiers"]["cloud"]
check("an effort set in a preference file reaches the record verbatim, and the why shows it",
      eff_rec["effort"] == "xhigh" and "effort xhigh" in eff_rec["why"],
      f"{eff_rec['effort']} / {eff_rec['why'][:200]}")
nopref_cloud = js("cloud", environ=env(TIER_PREFERENCES=str(NO_PREFS_PATH)))[1]["tiers"]["cloud"]
check("with no preference applying, effort is null",
      nopref_cloud["effort"] is None, str(nopref_cloud["effort"]))

# The Ollama address: tried in order, accepted only when the reply is Ollama's.
# The network is replaced (tr._http_get), so nothing here touches a socket.
import tier_resolve as tr  # noqa: E402,F811
LIVE_ENV = env()
LIVE_ENV.pop("TIER_FIXTURE_OLLAMA_TAGS")
OLLAMA_VERSION = '{"version": "0.13.0"}'
TAGS = (FIX / "ollama-tags.json").read_text(encoding="utf-8")


def with_network(table, fn):
    """Run fn with tr._http_get answering from `table` (url -> body or Exception)."""
    real_get, seen = tr._http_get, []

    def fake(url, timeout):
        seen.append(url)
        got = table.get(url, ConnectionRefusedError(f"no fake answer for {url}"))
        if isinstance(got, Exception):
            raise got if not isinstance(got, OSError) else got
        return got
    tr._http_get = fake
    tr.reset()
    try:
        return fn(), seen
    finally:
        tr._http_get = real_get
        tr.reset()


import urllib.error  # noqa: E402
refused = urllib.error.URLError(ConnectionRefusedError("connection refused"))
A, B = "http://127.0.0.1:11434", "http://[::1]:11434"

res, seen = with_network({A: None, A + "/api/version": OLLAMA_VERSION,
                          A + "/api/tags": TAGS},
                         lambda: tr._ollama_address(LIVE_ENV))
check("127.0.0.1 is tried first, and accepted when /api/version says Ollama",
      res["used"] == A and seen[0] == A + "/api/version" and not any("::1" in u for u in seen),
      f"{res['used']} {seen}")

res, seen = with_network({A + "/api/version": refused, A + "/api/tags": refused,
                          B + "/api/version": OLLAMA_VERSION},
                         lambda: tr._ollama_address(LIVE_ENV))
check("first address refused, second is Ollama: the second is used",
      res["used"] == B, str(res))
check("...and the record says why the first was rejected and which address was used",
      res["tried"][0]["address"] == A and not res["tried"][0]["accepted"]
      and "refused" in res["tried"][0]["why"].lower() and res["tried"][1]["accepted"]
      and B in res["why"] and A in res["why"], str(res["tried"]))

lm_like = {A + "/api/version": '{"error": "Unexpected endpoint or method"}',
           A + "/api/tags": '{"error": "Unexpected endpoint or method"}',
           B + "/api/version": refused, B + "/api/tags": refused}
res, seen = with_network(lm_like, lambda: tr._ollama_address(LIVE_ENV))
check("an address that answers but is not Ollama is rejected, and nothing is accepted",
      res["used"] is None and all(not t["accepted"] for t in res["tried"]), str(res))
check("...with its reason: no version string / not Ollama's shape",
      "'version'" in res["tried"][0]["why"] and "shape" in res["tried"][0]["why"],
      res["tried"][0]["why"])

notollama_then_ollama = dict(lm_like)
notollama_then_ollama[B + "/api/version"] = OLLAMA_VERSION
res, seen = with_network(notollama_then_ollama, lambda: tr._ollama_address(LIVE_ENV))
check("first address answers but isn't Ollama, second is: the second is used",
      res["used"] == B and not res["tried"][0]["accepted"], str(res["tried"]))

tags_only = {A + "/api/version": urllib.error.HTTPError(A, 404, "nf", {}, None),
             A + "/api/tags": TAGS}
res, seen = with_network(tags_only, lambda: tr._ollama_address(LIVE_ENV))
check("an older Ollama with no /api/version is still accepted on /api/tags' shape",
      res["used"] == A and "shape" in res["tried"][0]["why"], str(res["tried"]))

res, seen = with_network({"http://127.0.0.1:9/api/version": OLLAMA_VERSION},
                         lambda: tr._ollama_address(dict(LIVE_ENV, TIER_OLLAMA_BASE="http://127.0.0.1:9")))
check("TIER_OLLAMA_BASE is the only candidate when set",
      res["used"] == "http://127.0.0.1:9" and len(res["tried"]) == 1
      and not any("11434" in u for u in seen), f"{res['used']} {seen}")

res, seen = with_network({"http://127.0.0.1:9/api/version": refused,
                          "http://127.0.0.1:9/api/tags": refused,
                          A + "/api/version": OLLAMA_VERSION},
                         lambda: tr._ollama_address(dict(LIVE_ENV, TIER_OLLAMA_BASE="http://127.0.0.1:9")))
check("an explicit override that is not Ollama is refused, never quietly replaced by a default",
      res["used"] is None and not any("11434" in u for u in seen), f"{res['used']} {seen}")

# end to end through resolve_tier: live inventory path, with the fake network
def resolve_live(table):
    return with_network(table, lambda: tr.resolve_tier(
        "cloud", environ=LIVE_ENV, smoke=False))[0]


ok_cloud = resolve_live({B + "/api/version": OLLAMA_VERSION, A + "/api/version": refused,
                         A + "/api/tags": refused, B + "/api/tags": TAGS})
check("cloud resolves through the second address when the first refuses",
      not ok_cloud["refused"] and ok_cloud["endpoint"] == B
      and ok_cloud["model"] in cloud_names,
      f"{ok_cloud.get('endpoint')} {ok_cloud.get('model')} {ok_cloud.get('missing')}")
check("...and the cloud record states which address was used and why the other was rejected",
      ok_cloud["ollama_address"]["used"] == B
      and ok_cloud["ollama_address"]["tried"][0]["address"] == A
      and not ok_cloud["ollama_address"]["tried"][0]["accepted"],
      str(ok_cloud.get("ollama_address")))
bad_cloud = resolve_live(lm_like)
check("no address is Ollama: cloud REFUSES by name, naming each address and its reason",
      bad_cloud["refused"] and A in bad_cloud["missing"] and B in bad_cloud["missing"]
      and bad_cloud["model"] is None, bad_cloud.get("missing", "")[:250])
check("...and the refusal's record carries the rejected addresses",
      len(bad_cloud["ollama_address"]["tried"]) == 2 and bad_cloud["ollama_address"]["used"] is None,
      str(bad_cloud.get("ollama_address")))
check("fixture mode probes no address and says so",
      doc["tiers"]["cloud"]["ollama_address"]["mode"] == "fixture"
      and doc["tiers"]["cloud"]["ollama_address"]["tried"] == [],
      str(doc["tiers"]["cloud"].get("ollama_address")))
tr.reset()

# --- 13. the per-environment cache is one probe, not one per node -----------
# Resolving four tiers for a spec with twenty nodes must not probe twenty times.
# The counter is the observable: it is the only way to see a cache from outside.
import tier_resolve as tr  # noqa: E402  (ROOT/scripts put on the path above)

# smoke=False on every call below, deliberately: a forgotten flag here would
# send a real call to the developer's own daemon from inside a unit test.
tr.reset()
e1 = env()
tr.resolve_tier("cloud", environ=e1, smoke=False)
tr.resolve_tier("cloud", environ=e1, smoke=False)
first = dict(tr.DISCOVERY_CALLS)
check("two resolutions in one environment probe the daemon once",
      first.get("ollama-tags") == 1, str(first))
e2 = env(TIER_FIXTURE_OLLAMA_TAGS=str(FIX / "ollama-tags-unnamed-cloud.json"))
tr.resolve_tier("cloud", environ=e2, smoke=False)
check("a changed environment re-probes instead of reusing the stale answer",
      tr.DISCOVERY_CALLS.get("ollama-tags") == 2, str(tr.DISCOVERY_CALLS))
check("the cache does not leak between tiers that share a source",
      tr.resolve_tier("local", environ=e1, smoke=False) and
      tr.DISCOVERY_CALLS.get("lmstudio-models") == 1,
      str(tr.DISCOVERY_CALLS))
check("the cache is cleared by reset(), so the next caller starts clean",
      (tr.reset() or tr.DISCOVERY_CALLS == {}), str(tr.DISCOVERY_CALLS))

# --- 14. the paid smoke path: built, inspected, and never run ---------------
# A Claude or Codex smoke call bills a subscription, so this suite does not send
# one -- but the argv that WOULD be sent is data, and this is the only way to
# check it without spending anything. It is checked here because the alternative
# is finding out on Scott's bill that the prompt was interpolated into a shell
# string or that a flag went missing.
cargv = tr._smoke_argv("claude", "fable", exe="C:/x/claude.CMD")
check("the claude smoke argv keeps the prompt and the model as separate argv"
      " elements -- nothing is interpolated into a command line",
      cargv == ["C:/x/claude.CMD", "-p", tr.SMOKE_PROMPT, "--model", "fable"],
      str(cargv))
check("the smoke prompt is tiny and the ceiling is routing's own",
      len(tr.SMOKE_PROMPT) < 40 and tr.SMOKE_MAX_TOKENS <= 512,
      f"{tr.SMOKE_PROMPT!r} {tr.SMOKE_MAX_TOKENS}")
xargv = tr._smoke_argv("codex", "gpt-5.6-sol", exe="C:/x/codex.CMD")
check("the codex smoke argv names the model and pins a read-only sandbox",
      xargv[0] == "C:/x/codex.CMD" and "gpt-5.6-sol" in xargv
      and "read-only" in " ".join(xargv), str(xargv))
try:
    tr._smoke_argv("ollama", "x")
    check("a backend with no smoke command raises instead of running something"
          " else", False, "no exception was raised")
except tr.UsageError as e:
    check("a backend with no smoke command raises instead of running something"
          " else", "ollama" in str(e), str(e))
check("without --smoke-paid, a subscription backend is never probed even with"
      " smoke ON -- it resolves on the listing and says why",
      tr._smoke({"backend": "claude", "model": "fable", "engine": None},
                env(), smoke=True, paid=False)[1] == "listing"
      and "subscription" in tr._smoke({"backend": "claude", "model": "fable",
                                       "engine": None}, env(), smoke=True,
                                      paid=False)[2])
check("and LM Studio is never probed even when smoke is on and paid is on",
      tr._smoke({"backend": "openai-compat", "model": "m", "engine": "lmstudio"},
                env(), smoke=True, paid=True) == (
          False, "listing", tr.LMSTUDIO_SMOKE_NEVER[1]))

print()
bad = [n for n, ok, _ in results if not ok]
tail = f" ({len(skipped)} skipped: {'; '.join(skipped)})" if skipped else ""
if bad:
    print(f"FAIL: {len(bad)}/{len(results)} - {'; '.join(bad)}{tail}")
    sys.exit(1)
print(f"PASS: {len(results)} tier_resolve.py checks{tail}")
