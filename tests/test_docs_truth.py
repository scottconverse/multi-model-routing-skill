# SPDX-License-Identifier: MIT
"""Do this skill's own documents tell the truth?

Three ways prose in this repo has gone stale, each of which shipped:

1. **Version drift.** `README.md` and `docs/MANUAL.md` both said `v0.3.6`
   while `.claude-plugin/plugin.json` said `0.3.10` -- for four releases. The
   plugin manifest is what a consumer reads; the human docs are what a person
   reads. When they disagree, both are wrong about something.
2. **Model names with no instrument behind them.** `SKILL.md` routed batch work
   to a Codex slug the machine's own list did not carry, and `cross-agent.md`
   offered three Gemini tiers that `agy models` had already retired. A name in
   prose is a claim that this machine can reach it; nothing in the old files
   checked that claim against anything.
3. **A description over the platform's limit.** The skill's front-matter
   `description` is capped at 1024 characters by the platform that loads it,
   and routing has already shipped over the cap once. Nothing measured it.

So this suite exists to make each of those a failing check rather than a
discovery. It reads only files in this repo -- no daemon, no network, no CLI --
by treating the committed captures under `tests/fixtures/` as the record of
what the machine's own listings said, and requiring every model id in prose to
appear in one of them or in an explicit allow-list below that carries a reason.

The blind spot, stated rather than hidden: a capture is a photograph. This
suite proves prose agrees with the *photograph*, not with the machine today. A
listing that moved since the capture is caught by re-running the discovery
command, not here -- which is why every capture's command and date is recorded
in CAPTURES and each one is required to be named by the document that leans on
it. A model id whose family is not in FAMILIES is not scanned at all; that list
is meant to grow when a new family shows up in prose.

Run: python3 tests/test_docs_truth.py
"""
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

# --- what the prose is allowed to be checked against ------------------------

# Every committed capture of a live listing, with the command that produced it,
# the date it was taken, and the document that must name it. The last field is
# the point: a capture nobody can find is a claim with no source, so the doc
# that quotes its names has to point at it.
CAPTURES = {
    # Another suite's pinned input (test_tier_resolve.py asserts a candidate
    # named gpt-6-astra), so it is read here as captured and never refreshed.
    # It is also a known-generous source: it carries 7 slugs where the live
    # command printed 6 on the same day, which means a name in prose that only
    # this file vouches for may already be gone. That is why the prose is keyed
    # to the live command and this suite is not the last word on a Codex slug.
    "tests/fixtures/codex-models-list.txt": (
        "bash scripts/codex_models.sh --list", "2026-09-23", "references/codex.md"),
    "tests/fixtures/agy-models-list.txt": (
        '"%LOCALAPPDATA%/agy/bin/agy.exe" models', "2026-09-23",
        "references/cross-agent.md"),
    "tests/fixtures/opencode-zen-models.json": (
        "curl -s https://opencode.ai/zen/v1/models", "2026-09-23", "SKILL.md"),
    "tests/fixtures/ollama-tags.json": (
        "the Ollama daemon's /api/tags", "2026-09-23", None),
    "tests/fixtures/lmstudio-models.json": (
        "LM Studio's /v1/models", "2026-09-23", None),
}

# Documents that are PROSE about this machine's models. Excluded, with reasons:
#   CHANGELOG.md          -- a record of what was true then. Renaming a retired
#                            model in it would make the history wrong.
#   docs/evidence/*       -- a dated measurement report, which necessarily names
#                            the models it measured, including retired ones.
#   docs/audits, plans/   -- dated internal notes, same reason.
#   tests/*               -- code, whose fixtures are the discoverable set.
PROSE = (
    "SKILL.md",
    "README.md",
    "CONTRIBUTING.md",
    "agents/openai.yaml",
    "docs/MANUAL.md",
    "docs/index.html",
    "docs/DISCUSSIONS_SEED.md",
    "references/benchmarks.md",
    "references/codex.md",
    "references/cross-agent.md",
    "references/local-backends.md",
    "references/local-excludes.example",
    "references/local-notes.example.md",
)

# Model families this repo's prose talks about. A token starting with one of
# these is treated as a model id and must be accounted for.
FAMILIES = (
    "claude", "gpt", "gemini", "deepseek", "glm", "kimi", "minimax", "qwen",
    "nemotron", "mistral", "gemma", "llama", "grok", "phi", "granite", "olmo",
    "exaone", "smollm", "devstral", "codestral", "muse-spark", "mimo", "ling",
    "jev", "space-bunny",
)

# Names that are NOT on this machine's listings, kept on purpose, each with the
# reason it is allowed to stay. A (file, token) pair here may not also be
# discoverable -- an exemption for something that exists is a stale exemption,
# and the check below fails on one.
ALLOWED = {
    ("references/benchmarks.md", "gemma-4-31b"):
        "an Epoch AI composite row; the id is the table's, and this machine's "
        "local listing carries the gemma4 tag instead",
    ("references/benchmarks.md", "gemma-4-31b-it"):
        "an Epoch AI composite row (CC-BY, 2026-08-09); a benchmark row is not "
        "an inventory",
    ("references/benchmarks.md", "gemma-4-26b-a4b"):
        "an Epoch AI composite row named as part of the owner's comparison set",
    ("references/benchmarks.md", "qwen3-6-27b"):
        "an Epoch AI composite row named as part of the owner's comparison set",
    ("references/codex.md", "gpt-5.5-level"):
        "a quality phrase built out of a live slug's version ('GPT-5.5-level "
        "quality'), not an id anything routes to",
    ("SKILL.md", "qwen3.6:8b"):
        "the plain-tag half of an illustrative pair, showing that the local and "
        "cloud halves of the Ollama daemon differ only by tag; the daemon's "
        "real ids are the ollama-tags captures",
    ("README.md", "qwen2.5:7b"):
        "an illustrative call_local.sh argument in a copy-paste example, not a "
        "claim about what this machine serves",
    ("docs/MANUAL.md", "qwen2.5:7b"):
        "an illustrative call_local.sh argument in a copy-paste example, and the "
        "plain-tag half of the pair that shows the daemon's two halves differ "
        "only by tag; not a claim about what this machine serves",
    ("references/cross-agent.md", "qwen2.5:7b"):
        "an illustrative call_local.sh argument in a copy-paste example, not a "
        "claim about what this machine serves",
    ("references/cross-agent.md", "gemma4:e4b"):
        "an illustrative local model in a call example; the machine's real "
        "local ids are in the lmstudio and ollama captures",
}

# --- reading the tree ------------------------------------------------------

def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8", errors="replace")


def discoverable():
    """Every model id a committed capture or preference file records."""
    ids = set()

    for line in read("tests/fixtures/codex-models-list.txt").split():
        ids.add(line.strip().lower())

    for line in read("tests/fixtures/agy-models-list.txt").splitlines():
        if line.strip():
            ids.add(line.split("\t")[0].strip().lower())

    for rel, key in (("tests/fixtures/opencode-zen-models.json", "id"),
                     ("tests/fixtures/lmstudio-models.json", "id"),
                     ("tests/fixtures/ollama-tags.json", "name")):
        data = json.loads(read(rel))
        for row in data.get("data") or data.get("models") or []:
            if row.get(key):
                ids.add(str(row[key]).strip().lower())

    prefs = json.loads(read("references/tier-preferences.json"))
    for entries in prefs.get("preferences", {}).values():
        for entry in entries:
            ids.add(str(entry["name"]).strip().lower())

    return ids


DISCOVERABLE = discoverable()


def is_known(token):
    """True if a capture records this id, or the family it names.

    `gemini-3.6-flash` is known when the listing carries `gemini-3.6-flash-low`:
    naming a family the machine offers is a claim the listing can back. Naming
    `gemini-3.5-flash-high` is not, which is exactly the stale row this check
    was written to catch.
    """
    token = token.lower()
    if token in DISCOVERABLE:
        return True
    return any(d.startswith(token + "-") or d.startswith(token + ":")
               for d in DISCOVERABLE)


# --- extracting candidates from prose --------------------------------------

FAMILY_RE = re.compile(r"\b(?:" + "|".join(FAMILIES) + r")[a-z0-9._:+-]*", re.I)
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
NON_ID = re.compile(r"(/|\\|\s)")
NOT_AN_ID_SUFFIX = (".md", ".py", ".sh", ".json", ".txt", ".yaml", ".yml",
                    ".html", ".csv", ".zip", ".example")


def plausible(token):
    """Is this token shaped like a model id rather than a path, flag or version?

    The backtick pass is what catches a family this file's FAMILIES list has not
    heard of yet -- a new vendor's name in prose arrives backticked long before
    anyone updates a regex here.
    """
    if not token or NON_ID.search(token) or len(token) > 40:
        return False
    if not re.search(r"[a-z]", token, re.I) or not re.search(r"\d", token):
        return False
    if not re.search(r"[-:.]", token):
        return False
    if token.startswith(("-", ".")) or token.endswith(NOT_AN_ID_SUFFIX):
        return False
    if re.fullmatch(r"v?\d+(\.\d+)*", token):          # 0.3.10, 127.0.0.1
        return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", token):      # a date
        return False
    return True


def tidy(token):
    """Drop a trailing glob or dangling dash.

    `gpt-oss-120b-*` names the family `gpt-oss-120b`, and the prefix rule in
    is_known is what answers for a family. A trailing star or hyphen is never
    part of a real id, so normalizing it cannot hide one.
    """
    return token.rstrip("*").rstrip("-") or "*"


def candidates(text):
    """(token, in_backticks) for everything in `text` shaped like a model id."""
    out = {}
    for m in FAMILY_RE.finditer(text):
        token = tidy(m.group(0))
        if plausible(token):
            out.setdefault(token.lower(), False)
    for m in BACKTICK_RE.finditer(text):
        token = tidy(m.group(1).strip())
        if plausible(token) and not token.startswith("--"):
            out[token.lower()] = True
    return out


# --- the harness, copied from the other suites ------------------------------

results = []


def _say(text):
    """print() that cannot die on a character the console codepage lacks."""
    enc = sys.stdout.encoding or "ascii"
    print(text.encode(enc, "backslashreplace").decode(enc))


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    _say(f"  {'ok  ' if cond else 'FAIL'} {name}"
         + (f"  - {detail}" if detail and not cond else ""))


# --- 1. one version, agreed on by everything that states one ----------------

manifest = json.loads(read(".claude-plugin/plugin.json"))
VERSION = manifest["version"]
check("plugin.json carries a x.y.z version",
      bool(re.fullmatch(r"\d+\.\d+\.\d+", VERSION)), VERSION)

for rel in ("README.md", "docs/MANUAL.md"):
    found = re.findall(r"\*\*Version: v?([0-9][0-9.]*)\*\*", read(rel))
    check(f"{rel} states exactly one version",
          len(found) == 1, f"found {found}")
    check(f"{rel}'s version is the manifest's ({VERSION})",
          found == [VERSION], f"found {found}")

changelog = read("CHANGELOG.md")
check(f"CHANGELOG.md has a section for {VERSION}",
      re.search(r"^## \[" + re.escape(VERSION) + r"\]", changelog, re.M)
      is not None,
      "headings: " + ", ".join(re.findall(r"^## \[([^\]]+)\]", changelog,
                                          re.M)[:4]))
headings = re.findall(r"^## \[([^\]]+)\]", changelog, re.M)
check("CHANGELOG.md's sections run newest first (Unreleased, then the version "
      "the manifest states)",
      headings[:2] == ["Unreleased", VERSION], f"headings: {headings[:3]}")

# --- 2. the description the platform loads stays inside its limit -----------

skill = read("SKILL.md")
front = skill.split("---", 2)[1] if skill.startswith("---") else ""
desc_lines = []
for line in front.splitlines():
    if line.startswith("description:"):
        desc_lines = [line.split(":", 1)[1].strip()]
        continue
    if desc_lines and line.startswith(" ") and not line.strip().endswith(":"):
        desc_lines.append(line.strip())
    elif desc_lines and not line.startswith(" "):
        break
DESCRIPTION = " ".join(part for part in desc_lines if part not in (">", ">-", "|"))
DESCRIPTION = DESCRIPTION.strip().strip('"').strip("'").strip()
check("SKILL.md's front matter has a description to measure",
      len(DESCRIPTION) > 200, f"{len(DESCRIPTION)} chars: {DESCRIPTION[:80]!r}")
check("SKILL.md's description is inside the platform's 1024-character cap",
      len(DESCRIPTION) <= 1024, f"{len(DESCRIPTION)} chars")
check("SKILL.md's description is not padded out to the cap",
      len(DESCRIPTION) <= 1000, f"{len(DESCRIPTION)} chars; leave headroom")

# --- 3. every script SKILL.md names is actually shipped in the payload ------

payload = read("install.py")
named = sorted(set(re.findall(r"scripts/[A-Za-z0-9_.-]+\.(?:sh|py)", skill)))
check("SKILL.md names the scripts it depends on",
      len(named) >= 3, f"found {named}")
for rel in named:
    check(f"SKILL.md's {rel} ships in install.py's PAYLOAD",
          f'"{rel}"' in payload)
    check(f"SKILL.md's {rel} exists in this tree",
          (ROOT / rel).is_file())

# --- 4. every model id in prose has an instrument or a stated reason --------

scanned = {}
for rel in PROSE:
    if not (ROOT / rel).is_file():
        check(f"{rel} exists to be scanned", False)
        continue
    scanned[rel] = candidates(read(rel))

total_candidates = sum(len(v) for v in scanned.values())
unknown = {}
for rel, found in scanned.items():
    for token, backticked in found.items():
        if is_known(token) or (rel, token) in ALLOWED:
            continue
        unknown.setdefault(token, []).append(rel)

check("the scan read every document it claims to read",
      len(scanned) == len(PROSE), f"{len(scanned)} of {len(PROSE)}")
check("the scan found model ids at all (it cannot pass by finding none)",
      total_candidates >= 30, f"{total_candidates} candidates")
check("most of the ids in prose are backed by a capture",
      total_candidates - len(unknown) >= 25,
      f"{total_candidates - len(unknown)} of {total_candidates} known")

for token, where in sorted(unknown.items()):
    check(f"'{token}' in {', '.join(where)} is discoverable or allowed",
          False,
          "not in any capture and not in ALLOWED -- either point the prose at "
          "the discovery command, or add a (file, token) reason to ALLOWED")

# --- 5. the allow-list keeps itself honest ---------------------------------

check("every allow-list entry carries a reason",
      all(isinstance(r, str) and len(r) > 30 for r in ALLOWED.values()),
      f"{[k for k, v in ALLOWED.items() if not isinstance(v, str) or len(v) <= 30]}")
check("every allow-list entry names a file this suite actually scans",
      all(rel in PROSE for rel, _ in ALLOWED),
      f"{sorted({rel for rel, _ in ALLOWED if rel not in PROSE})}")
stale_exemptions = sorted(f"{rel}:{tok}" for (rel, tok) in ALLOWED
                          if is_known(tok))
check("nothing on the allow-list is also discoverable (an exemption for "
      "something that exists is a stale exemption)",
      not stale_exemptions, f"{stale_exemptions}")
unused = sorted(f"{rel}:{tok}" for (rel, tok) in ALLOWED
                if tok not in scanned.get(rel, {}))
check("every allow-list entry is needed (the name it exempts really appears in "
      "that file)", not unused, f"dead entries: {unused}")

# --- 6. a capture nobody names is a source nobody can read ------------------

for rel, (command, date, pointing_doc) in CAPTURES.items():
    check(f"{rel} is present", (ROOT / rel).is_file())
    if pointing_doc is None:
        continue
    check(f"{pointing_doc} points at {rel}, the capture behind its names",
          rel in read(pointing_doc),
          f"add a line naming {rel} ({command}, {date})")

print()
bad = [n for n, ok in results if not ok]
if bad:
    print(f"FAIL: {len(bad)}/{len(results)} - {'; '.join(bad)}")
    sys.exit(1)
print(f"PASS: {len(results)} docs-truth checks")
