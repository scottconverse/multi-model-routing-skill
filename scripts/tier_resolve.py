#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Scott Converse
"""Resolve a workflow tier to a concrete backend, model, endpoint and meter.

A tier names an INTENT. This script answers "on THIS machine, right now, what
does that intent mean" -- and it answers with its reasons, because a resolution
nobody can audit is the same thing as a hard-coded list wearing a costume.

    python scripts/tier_resolve.py --tier all             # all five, human text
    python scripts/tier_resolve.py --tier cloud --json    # one tier, machine text
    python scripts/tier_resolve.py --tier all --json --no-smoke

The five tiers:
    planner      plan, coordinate, audit, push   Claude, then Codex
    implementer  ordinary implementation work    Claude Sonnet (same subscription
                                                 meter as planner; Claude only)
    worker       coding and mechanical bulk      Claude, then Codex
    cloud    metered, someone else's metal   Ollama <name>:cloud
    local    free, private, this machine     LM Studio, local Ollama

Shape, and why it is this shape. This is the same problem `step_shell` solves in
WorkflowWright's scaffolder -- pick a concrete thing on this machine, prove it
before handing it real work, never let a fallback quietly win -- so it has the
same five properties, deliberately:

  1. Ordered candidates, each with a why-rejected. Every candidate considered is
     reported with the reason it was taken or left.
  2. An override that is the ONLY candidate. WORKFLOW_TIER_<NAME> (below) does
     not compete with the automatic candidates, and it is verified against the
     machine's own inventory: an override naming a model the CLI does not offer
     refuses rather than being taken on trust.
  3. Prove capability, not presence. routing's own rule: a backend counts as
     available only after a one-word smoke reply. A model in /api/tags that
     cannot answer "OK" is not available, and the record says which of the two
     it was.
  4. A per-environment cache, so a resolution is one probe and not one per node.
  5. A written list of what it does not prove -- at the end of this docstring,
     in the JSON, and in every refusal.

AN EMPTY TIER IS A NAMED REFUSAL. It names the tier, the probe it tried, what
was missing and the one-line fix. It NEVER falls through to another tier: a
silent fall from cloud to local looks exactly like success and spends a
different meter.

Environment variables it honours
--------------------------------
Discovery (all optional; a set value REPLACES the live probe for that source,
which is how the test suite runs with Ollama and LM Studio stopped. A fixture
that cannot be read is a failure of the probe, never a quiet fall back to the
network -- a test that silently went live would be measuring this machine and
calling it the fixture):

    TIER_FIXTURE_CLAUDE_HELP      file holding `claude --help` stdout
    TIER_FIXTURE_CODEX_LIST       file holding `codex_models.sh --list` stdout
    TIER_FIXTURE_OLLAMA_TAGS      file holding /api/tags JSON
    TIER_FIXTURE_LMSTUDIO_MODELS  file holding /v1/models JSON

The local-exclude list is per machine and is the one thing here that can only
REMOVE a candidate:

    TIER_LOCAL_EXCLUDES   default <this script>/../references/local-excludes

One glob per line, "#" comments, in a file that is git-ignored on purpose: it
names ids that exist on one machine and nowhere else (another harness's private
profiles, which must not be loaded from outside the tool that owns them). A
model it matches is REJECTED for the local tier, and the record prints the file
and the line that did it -- never a silent absence. Nothing like it ships: the
.example shows the syntax and contains no pattern.

The preference file is NOT a discovery source and cannot invent a candidate:

    TIER_PREFERENCES      default <this script>/../references/tier-preferences.json

It is a shipped, dated, EDITABLE order: per tier, a list of {"name", "source",
"date"}. It reorders what discovery found and nothing else -- a name it lists
that this machine does not have is skipped -- and where none of its names
applies, the record says which rule decided instead. That is the whole point:
the rule it replaces was "smallest published parameter count", which picked a
model that fixed 2 of 7 measured bugs over ones that fixed 7.

Endpoints (documented, not discovered -- the two engines are found by their
well-known local ports). Which loopback address Ollama answers on is a fact about
THIS machine and has differed between machines (2026-10-24 here: 127.0.0.1:11434
is Ollama and [::1]:11434 refuses), so the address is not hard-coded: the
candidates are tried in order -- http://127.0.0.1:11434, then http://[::1]:11434
-- and one is accepted ONLY when its reply identifies it as Ollama (/api/version
returns {"version": ...}, or /api/tags has Ollama's shape). An address that
refuses, or answers as something else (LM Studio, any other server), is rejected
and the record says which and why. If none is Ollama the cloud and local tiers
refuse by name; nothing falls back silently.

    TIER_OLLAMA_BASE      explicit override: the ONLY candidate when set (it is
                          still checked for being Ollama). Default: the two above
    TIER_LMSTUDIO_BASE    default http://127.0.0.1:1234
    WORKFLOW_BASH         the bash that runs scripts/call_local.sh for a smoke
                          probe, when the one on PATH cannot read this tree

The override, one per tier, and the only candidate when it is set:

    WORKFLOW_TIER_PLANNER=backend=claude,model=opus
    WORKFLOW_TIER_CLOUD=backend=openai-compat,model=gpt-oss:20b-cloud,endpoint=http://127.0.0.1:11434

    Comma-separated key=value pairs -- not a colon-separated triple, because
    both the model names and the URLs carry colons (`gpt-oss:20b-cloud`,
    `http://[::1]:11434`) and any split on ":" would be a guess. Keys: backend
    (required), model (required), endpoint (required for openai-compat, which
    has no default one). An unknown key, a missing backend or model, an
    openai-compat target with no endpoint, or an empty value is a usage error
    that names what is wrong -- exit 2, no probing, no guessing.

What this script does NOT prove (the honest list, also in --json and in every
refusal's record):

  * That a model answers. Claude, Codex and LM Studio are never smoke-probed
    here: the first two bill a subscription, and a call to LM Studio can load a
    model (PROJECT-BRIEF rule 7). For those, "available" means the vendor's own
    listing said so -- the record calls that `listing` and sets proved=false. A
    role name the CLI's help text never mentions is the case a listing cannot
    settle at all: the record calls it `unproven`, because nothing on this
    machine has said it exists and nothing has said it does not. Silence in a
    list of examples is not an inventory answer, so it never rejects a role name.
  * That a model is any good. The defaults come from the inventory's own
    metadata and the vendor's own order, never from a benchmark. Run
    scripts/benchmarks.sh for measured scores; this resolver refuses to invent
    one.
  * That the whole run will work. The smoke reply is one word: it proves the
    call path, not the context window, tool use or long-prompt behaviour.
  * That a local model fits in RAM. Nothing here measures memory; see
    references/local-backends.md.
  * What a run will cost. A price key is carried for the cloud tier (the
    remote_model, which is what a price table joins on); no dollar figure is
    computed, and the real bill is Ollama's usage page.
  * Anything after this process exits. The cache is in-process and keyed on the
    environment, so the next process probes again.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

TIERS = ("planner", "implementer", "worker", "cloud", "local")

# The two local engines are found by port, not by asking. LM Studio has one
# default address. Ollama has an ORDERED list of candidates, because which
# loopback it answers on differs by machine and an older note that hard-coded
# [::1] (on the belief that 127.0.0.1:11434 was LM Studio's) is wrong here: an
# address is accepted only when its reply identifies it as Ollama
# (see _ollama_address).
OLLAMA_CANDIDATES = ("http://127.0.0.1:11434", "http://[::1]:11434")
DEFAULT_ENDPOINTS = {
    "ollama": OLLAMA_CANDIDATES[0],
    "lmstudio": "http://127.0.0.1:1234",
}
ADDRESS_TIMEOUT = 3           # a loopback that cannot answer in this long is not Ollama
ENDPOINT_ENV = {"ollama": "TIER_OLLAMA_BASE", "lmstudio": "TIER_LMSTUDIO_BASE"}

# One source per discovery mechanism. The key is also the DISCOVERY_CALLS key,
# so a test can see how many times a source was actually probed.
SOURCES = {
    "claude-help": "claude --help, reading the --model text for names",
    "codex-list": "bash scripts/codex_models.sh --list",
    "ollama-tags": "GET {ollama}/api/tags, keeping entries with a remote_host",
    "lmstudio-models": "GET {lmstudio}/v1/models",
}
FIXTURE_ENV = {
    "claude-help": "TIER_FIXTURE_CLAUDE_HELP",
    "codex-list": "TIER_FIXTURE_CODEX_LIST",
    "ollama-tags": "TIER_FIXTURE_OLLAMA_TAGS",
    "lmstudio-models": "TIER_FIXTURE_LMSTUDIO_MODELS",
}
BACKEND_OF_SOURCE = {"claude-help": "claude", "codex-list": "codex",
                     "ollama-tags": "openai-compat",
                     "lmstudio-models": "openai-compat"}

# Which CLI-backed sources each capability tier prefers, in order, and the role
# names its hints look for. The hints are a PREFERENCE, never a catalog: each one
# is matched against what the CLI actually offers this minute, and one that is
# absent is reported as a rejected candidate naming what IS there. `None` means
# the tier takes the vendor's own catalog order -- the vendor maintains that
# list, and inventing a better order here would be a guess with a source.
TIER_SOURCES = {
    "planner": (("claude-help", ("fable", "opus")), ("codex-list", None)),
    # implementer: ordinary implementation work, Claude Sonnet only -- the same
    # discovery source and subscription meter as planner/worker, no Codex.
    "implementer": (("claude-help", ("sonnet",)),),
    "worker": (("claude-help", ("sonnet", "haiku")), ("codex-list", ("sol", "luna"))),
}

SMOKE_PROMPT = "Reply with exactly: OK"
SMOKE_MAX_TOKENS = 512        # routing's own documented smoke ceiling
PROBE_TIMEOUT = 20            # a local listing that cannot answer in this long
SMOKE_TIMEOUT = 180           # a smoke call may have to load weights first

# Why a backend is not smoke-probed. "paid" can be turned on with --smoke-paid;
# "never" cannot be turned on at all, because the reason is a rule, not a price.
SMOKE_POLICY = {
    "claude": ("paid", "a smoke call bills Scott's Claude subscription "
                       "(pass --smoke-paid to send it)"),
    "codex": ("paid", "a smoke call bills Scott's ChatGPT subscription "
                      "(pass --smoke-paid to send it)"),
    "openai-compat": ("always", "a local or metered daemon was asked directly"),
}
LMSTUDIO_SMOKE_NEVER = ("never", "PROJECT-BRIEF rule 7: a call to LM Studio can "
                                 "load a model, so this resolver never sends one")

NOT_PROVED = (
    "which models actually answer: Claude, Codex and LM Studio are never "
    "smoke-probed here (a subscription, or a call that can load a model), so "
    "their evidence is the vendor's own listing and not a one-word reply.",
    "that a model is any good: a tier's default comes from the preference file's "
    "order (references/tier-preferences.json -- a claim with a source and a date, "
    "not a measurement made here) and, where it names nothing available, from the "
    "inventory's own metadata and the vendor's own order. Run "
    "scripts/benchmarks.sh for measured scores.",
    "that a full run will work: a one-word smoke reply proves the call path, not "
    "the context window, tool use or long-prompt behaviour.",
    "that a local model fits in RAM: nothing here measures your memory "
    "(references/local-backends.md).",
    "what a run costs: a price key is carried for the cloud tier's remote_model, "
    "and no dollar figure is computed. The real bill is Ollama's usage page.",
    "anything after this process exits: the cache is in-process and keyed on the "
    "environment, so the next process probes again.",
)

# --------------------------------------------------------------- probe state
# Both caches are in-process and keyed on the environment, for the same reason
# scaffold_workflow's _PROVED_SHELL is: a spec with twenty agent nodes must
# resolve five tiers once, not eighty times. DISCOVERY_CALLS counts real probes,
# which is the only way to see a cache from outside it.
DISCOVERY_CALLS: dict = {}
_INVENTORY: dict = {}
_RESOLVED: dict = {}
_BASH: dict = {}


def reset():
    """Forget every cached probe. Public so a test can watch the cache work."""
    DISCOVERY_CALLS.clear()
    _INVENTORY.clear()
    _RESOLVED.clear()
    _BASH.clear()
    _OLLAMA_ADDR.clear()


class UsageError(Exception):
    """The command line or an override does not make sense: exit 2, no probe."""


# ------------------------------------------------------------------- helpers
_OLLAMA_ADDR: dict = {}


def _http_get(url, timeout):
    """GET a URL, return the body text. Separate so tests can replace the network."""
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _is_ollama_reply(base):
    """(True, how) when `base` identifies itself as Ollama, else (False, why-not).

    Evidence, in order: /api/version returning a JSON object with a string
    "version" (Ollama's own endpoint); else /api/tags returning {"models": [...]}
    whose entries carry Ollama's fields (name plus digest/modified_at/details).
    A refused connection, an HTTP error, a non-JSON body or another server's
    JSON is a rejection with its reason -- never a guess.
    """
    reasons = []
    try:
        doc = json.loads(_http_get(base + "/api/version", ADDRESS_TIMEOUT))
        if isinstance(doc, dict) and isinstance(doc.get("version"), str):
            return True, "/api/version answered a version object (" + doc["version"] + ")"
        reasons.append("/api/version answered JSON with no 'version' string")
    except (urllib.error.URLError, OSError, ValueError) as e:
        reasons.append(f"/api/version: {getattr(e, 'reason', e)}")
    try:
        doc = json.loads(_http_get(base + "/api/tags", ADDRESS_TIMEOUT))
        models = doc.get("models") if isinstance(doc, dict) else None
        if isinstance(models, list) and models and all(
                isinstance(m, dict) and m.get("name")
                and any(k in m for k in ("digest", "modified_at", "details"))
                for m in models):
            return True, "/api/tags has Ollama's shape (name + digest/modified_at/details)"
        reasons.append("/api/tags did not have Ollama's shape")
    except (urllib.error.URLError, OSError, ValueError) as e:
        reasons.append(f"/api/tags: {getattr(e, 'reason', e)}")
    return False, "; ".join(reasons)


def _ollama_address(environ):
    """{"used", "mode", "tried", "why"} for Ollama's address, cached per environment.

    Fixture mode (TIER_FIXTURE_OLLAMA_TAGS set) probes nothing: the address is the
    override or the first candidate and the record says so. Live, each candidate
    is asked in order and the first that identifies itself as Ollama is used;
    every other candidate is kept with its reason for being rejected.
    """
    override = (environ.get(ENDPOINT_ENV["ollama"]) or "").rstrip("/")
    fixture = bool(environ.get(FIXTURE_ENV["ollama-tags"]))
    key = (override, fixture)
    if key in _OLLAMA_ADDR:
        return _OLLAMA_ADDR[key]
    cands = [override] if override else list(OLLAMA_CANDIDATES)
    if fixture:
        res = {"used": cands[0], "mode": "fixture", "tried": [],
               "why": f"no address was probed: the Ollama inventory is a fixture "
                      f"({FIXTURE_ENV['ollama-tags']}), so {cands[0]} is only the "
                      f"address a record names"}
    else:
        tried, used = [], None
        for base in cands:
            if used is not None:
                tried.append({"address": base, "accepted": False,
                              "why": f"not probed: {used} was accepted first"})
                continue
            ok, why = _is_ollama_reply(base)
            if ok:
                used = base
                tried.append({"address": base, "accepted": True,
                              "why": f"accepted: {why}"})
            else:
                tried.append({"address": base, "accepted": False,
                              "why": f"rejected: {why}"})
        src = ("TIER_OLLAMA_BASE, the only candidate" if override
               else "the default candidates, tried in order")
        detail = "; ".join(f"{t['address']}: {t['why']}" for t in tried)
        if used:
            res = {"used": used, "mode": "live", "tried": tried,
                   "why": f"{used} is Ollama ({src}) -- {detail}"}
        else:
            res = {"used": None, "mode": "live", "tried": tried,
                   "why": f"no candidate address is Ollama ({src}) -- {detail}"}
    _OLLAMA_ADDR[key] = res
    return res


def _endpoint(environ, engine):
    if engine == "ollama":
        res = _ollama_address(environ)
        return res["used"] or (environ.get(ENDPOINT_ENV["ollama"])
                               or OLLAMA_CANDIDATES[0]).rstrip("/")
    return (environ.get(ENDPOINT_ENV[engine]) or DEFAULT_ENDPOINTS[engine]).rstrip("/")


def _probe_text(source, environ):
    text = SOURCES[source]
    if "{ollama}" in text:
        text = text.replace("{ollama}", _endpoint(environ, "ollama"))
    if "{lmstudio}" in text:
        text = text.replace("{lmstudio}", _endpoint(environ, "lmstudio"))
    return text


def _where(source, environ):
    """Where a candidate's evidence came from.

    "fixture" or "live" for the four discovery sources; the source's own name
    when nothing on this machine answered at all, which today means an override
    pointing at an endpoint no inventory covers -- and the record should say
    that, rather than claim a probe happened.
    """
    if source not in FIXTURE_ENV:
        return source
    return "fixture" if environ.get(FIXTURE_ENV[source]) else "live"


def _env_key(environ, smoke, paid):
    """What a cached answer depends on. Anything outside it is a stale answer."""
    watched = {k: v for k, v in environ.items()
               if k.startswith("TIER_") or k.startswith("WORKFLOW_") or k == "PATH"}
    return (tuple(sorted(watched.items())), bool(smoke), bool(paid))


def _same_endpoint(a, b):
    return (a or "").rstrip("/").lower() == (b or "").rstrip("/").lower()


def _parse_size(text):
    """A parameter count from the inventory's own string ("1.04T" -> 1040).

    None when the field is missing or is not a positive size. `minimax-m3:cloud`
    on this machine publishes "0", which is why zero is None too and sorts last
    rather than first: an absent measurement must never win a "smallest" rule.
    """
    m = re.match(r"^\s*([0-9]*\.?[0-9]+)\s*([bmkt]?)\s*$", text or "", re.I)
    if not m:
        return None
    n = float(m.group(1))
    unit = (m.group(2) or "b").lower()
    if n <= 0:
        return None
    return n * {"b": 1.0, "m": 1e-3, "k": 1e-6, "t": 1e3}[unit]


def _last_segment(name):
    return (name or "").rsplit("-", 1)[-1].lower()


def _matches(name, hint):
    """A role hint against a live name: the whole name, or its last segment.

    The last-segment form is what turns the design's `gpt-5.6-sol` into a rule
    that survives the vendor renaming the family: the role word is the tail of
    the slug. Deliberately not a substring match -- "sol" inside "solar" would be
    a silent wrong pick.
    """
    return hint.lower() in ((name or "").lower(), _last_segment(name))


# ---------------------------------------------------------------- preferences
# The order a tier tries its candidates in is a FITNESS claim, and the resolver
# has no way to measure fitness. What it had instead was a metadata rule --
# "smallest published parameter count" for cloud, "first in the listing" for
# local -- which is not fitness at all: on this machine it picked gpt-oss:20b,
# which fixed 2 of 7 measured bugs, while a model the daemon also offers fixed
# all 7 at a lower cost. So the order lives in a shipped, dated, EDITABLE file
# where each entry has to name its source, and the resolver only ever READS it.
# A preference is an order, never an inventory: it cannot add a candidate
# discovery did not find, and a name it lists that is not here is skipped with
# the record saying which rule decided instead.
PREFERENCE_ENV = "TIER_PREFERENCES"
PREFERENCE_FILE = os.path.join(os.pardir, "references", "tier-preferences.json")


def _preferences_path(environ):
    return environ.get(PREFERENCE_ENV) or os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), PREFERENCE_FILE))


def _pref_match(name, pref):
    """A preferred name against a discovered id: the id, or the id without its tag.

    The file is written by a person and the ids come from a daemon, so the two
    are not spelled the same: 'deepseek-v4.1-flash' has to match the daemon's
    'deepseek-v4.1-flash:cloud'. The tag is the only difference allowed --
    deliberately not a substring or last-segment match, so preferring "flash"
    cannot silently promote every family whose name ends in it.
    """
    name, pref = (name or "").lower(), (pref or "").lower()
    if not pref or not name:
        return False
    return pref in (name, name.split(":", 1)[0]) or \
        name in (pref, pref.split(":", 1)[0])


# ------------------------------------------------------ per-machine excludes
# The only mechanism here that removes a candidate, and it is deliberately a
# FILE rather than a rule in this script: which ids a machine must not load is a
# fact about that machine (another harness keeps private profiles in the same
# LM Studio instance; loading one from a general-purpose tier has caused an
# incident here), so the product ships the syntax and the machine owns the list.
LOCAL_EXCLUDES_ENV = "TIER_LOCAL_EXCLUDES"
LOCAL_EXCLUDES_FILE = os.path.join(os.pardir, "references", "local-excludes")


def _excludes_path(environ):
    return environ.get(LOCAL_EXCLUDES_ENV) or os.path.normpath(
        os.path.join(os.path.dirname(os.path.abspath(__file__)),
                     LOCAL_EXCLUDES_FILE))


def _local_excludes(environ):
    """(patterns, path, note) for this machine's local-model exclude list.

    `patterns` is a list of (glob, line number); the line number is carried
    because the record has to be able to say WHICH line excluded a model -- a
    rejection nobody can look up is a rejection nobody can fix.

    Pointed at a file that cannot be read, this is a usage error, exactly as a
    fixture that cannot be read is a failure of the probe: quietly treating
    "the list is missing" as "nothing is excluded" is how a machine rule stops
    being applied without anybody noticing. No file at the DEFAULT path is a
    different thing -- a machine that has no list -- and the note says so.
    """
    path = _excludes_path(environ)
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()
    except OSError as e:
        if environ.get(LOCAL_EXCLUDES_ENV):
            raise UsageError(f"{LOCAL_EXCLUDES_ENV} is set to {path} but it "
                             f"cannot be read: {e}")
        return [], path, (f"no per-machine local-exclude list at {path}, so no "
                          f"local model was excluded")
    patterns = []
    for lineno, line in enumerate(lines, start=1):
        text = line.strip()
        if text and not text.startswith("#"):
            patterns.append((text, lineno))
    if not patterns:
        return [], path, (f"the per-machine exclude list {path} names no pattern, "
                          f"so no local model was excluded")
    return patterns, path, (f"{len(patterns)} exclude pattern(s) applied from "
                            f"{path} (per-machine, untracked)")


def _excluded(model, patterns):
    """(pattern, line) for the first pattern that excludes this id, or None.

    Case-insensitively, because these are ids from a Windows-hosted engine and
    the list is written by hand: 'HALO/*' and 'halo/*' are meant to be the same
    rule. `*` crosses '/' -- fnmatch's own behaviour -- so 'halo/*' covers the
    harness's whole private namespace in one line.
    """
    for pattern, lineno in patterns:
        if fnmatch.fnmatchcase(model or "", pattern) or \
                fnmatch.fnmatchcase((model or "").lower(), pattern.lower()):
            return pattern, lineno
    return None


def _preferences(tier, environ):
    """(prefs, phrase, problem) for one tier, read from the preference file.

    `prefs` is the tier's ordered list of {"name", "source", "date"}; `phrase`
    names the file and its as-of date, so every record can say where an order
    came from; `problem` is set when the file exists but could not be understood
    -- a broken file must never read as "no preferences", the same rule the
    fixtures follow: a probe that cannot answer is a failure of the probe.
    """
    path = _preferences_path(environ)
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except OSError as e:
        reason = f"it could not be read ({e})"
        return [], path, reason
    except (json.JSONDecodeError, ValueError) as e:
        return [], path, f"it is not valid JSON ({e})"
    if not isinstance(doc, dict):
        return [], path, "it is not a JSON object"
    phrase = f"{path} (as of {doc.get('as_of') or 'undated'})"
    entries = (doc.get("preferences") or {}).get(tier) or []
    if not isinstance(entries, list):
        return [], phrase, f"its {tier!r} list is not a list"
    prefs = []
    for entry in entries:
        if isinstance(entry, dict) and entry.get("name"):
            eff = entry.get("effort")
            prefs.append({"name": str(entry["name"]),
                          "source": str(entry.get("source") or "no source given"),
                          "date": str(entry.get("date") or "undated"),
                          "effort": str(eff) if eff not in (None, "") else None})
    unnamed = len(entries) - len(prefs)
    if unnamed:
        return [], phrase, (f"{unnamed} of its {len(entries)} entr(ies) for the "
                            f"{tier} tier name no model")
    return prefs, phrase, None


def _preference_order(rows, tier, environ, fallback):
    """Order a tier's candidates by the preference file, and name the rule that decided.

    `fallback` is the rule this tier uses when no preferred name applies, and it
    is written into the record: a default chosen silently -- by list position or
    by size -- is the defect this file exists to fix, so the why has to say which
    rule produced it. Returns (rows, problem), where `problem` is a sentence for
    the record's notes when the file could not be understood.

    Only rows already verdict "candidate" are reordered. Which models the tier
    offers at all is still discovery's answer, and for the local tier that
    includes WHICH engine's models are offered.
    """
    prefs, phrase, problem = _preferences(tier, environ)
    cands = [r for r in rows if r["verdict"] == "candidate"]
    rest = [r for r in rows if r["verdict"] != "candidate"]
    if problem:
        source = f"{phrase} could not be used for this tier: {problem}"
    elif not prefs:
        source = f"{phrase} lists no preferred name for the {tier} tier"
    else:
        source = (f"none of the {len(prefs)} name(s) {phrase} lists for the "
                  f"{tier} tier is in this inventory")

    rank = {}
    for pos, pref in enumerate(prefs, start=1):
        for row in cands:
            if row["model"] in rank or not _pref_match(row["model"], pref["name"]):
                continue
            rank[row["model"]] = pos
            row["effort"] = pref["effort"]
            row["preference_why"] = (
                f"{phrase} names {pref['name']!r} #{pos} for the {tier} tier "
                f"(sourced: {pref['source']}; dated {pref['date']}; effort "
                f"{pref['effort'] or 'not set'})")
    if rank:
        cands.sort(key=lambda r: rank.get(r["model"], len(prefs) + 1))
        return cands + rest, problem

    why = (f"no preferred name applied -- {source} -- so {fallback}")
    for row in cands:
        row["preference_why"] = why
    if cands:
        cands[0]["why"] += "; " + why
    return cands + rest, problem


# ----------------------------------------------------------------- discovery
def _read_fixture(source, environ):
    """(text, note) for a fixture source, or (None, why-not)."""
    var = FIXTURE_ENV[source]
    path = environ.get(var)
    if not path:
        return None, None
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read(), f"fixture {path} ({var})"
    except OSError as e:
        return None, f"{var} is set to {path} but it cannot be read: {e}"


def _bash(environ):
    """A bash that can read THIS tree, or None (the reason is left in _BASH).

    The smoke probe runs scripts/call_local.sh, so the bash has to be one that
    can be handed a path in this tree. Being on PATH is not evidence of that: on
    Windows the System32 bash is the WSL launcher, which cannot see C:/ paths at
    all and reports it as a missing script. Same candidates and the same
    one-real-probe discipline as the scaffolder's step_shell and the suites'
    bash_for_tests -- a small deliberate copy rather than an import, because this
    script ships inside routing and must not depend on WorkflowWright.
    """
    key = ("bash", environ.get("WORKFLOW_BASH"), environ.get("PATH"),
           environ.get("ProgramFiles"), environ.get("ProgramFiles(x86)"))
    if key in _BASH:
        return _BASH[key]

    target = os.path.abspath(__file__).replace(os.sep, "/")
    tried = []
    override = environ.get("WORKFLOW_BASH")
    if override:
        candidates = [(override, None)]
    elif os.name != "nt":
        candidates = [("bash", None)]
    else:
        candidates = []
        for base in filter(None, (environ.get("ProgramFiles"),
                                  environ.get("ProgramFiles(x86)"))):
            for sub in ("Git/bin/bash.exe", "Git/usr/bin/bash.exe"):
                cand = os.path.join(base, sub)
                if os.path.exists(cand):
                    candidates.append((cand, None))
        found = shutil.which("bash", path=environ.get("PATH") or None)
        if found:
            lowered = found.lower()
            candidates.append((found, "the WSL launcher, which cannot read "
                                      "C:/ paths"
                                      if ("system32" in lowered
                                          or "windowsapps" in lowered) else None))

    for cand, rejected in candidates:
        if rejected:
            tried.append(f"{cand} - {rejected}")
            continue
        try:
            proc = subprocess.run([cand, "-c", 'test -r "$1"', "_", target],
                                  capture_output=True, timeout=PROBE_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as e:
            tried.append(f"{cand} - could not be started: {e}")
            continue
        if proc.returncode == 0:
            DISCOVERY_CALLS["bash"] = DISCOVERY_CALLS.get("bash", 0) + 1
            _BASH[key] = cand
            return cand
        tried.append(f"{cand} - started, but could not read {target}")

    _BASH[key] = None
    _BASH[("bash", "why")] = tried or ["no bash candidate was found at all"]
    return None


def _bash_why(environ):
    return "; ".join(_BASH.get(("bash", "why"), ["no bash found"]))


def _run(argv, environ, timeout):
    """Run one probe command, with text=True AND the encoding pinned.

    Pinning the encoding is not decoration: text=True alone decodes with the
    locale codepage, which on Windows is cp1252, and a CLI's own output is not
    ASCII -- the probe then dies in this script instead of reporting. The merged
    tree was fixed for exactly this once already.
    """
    try:
        return subprocess.run(argv, capture_output=True, text=True,
                              encoding="utf-8", errors="replace",
                              timeout=timeout, env=environ)
    except (OSError, subprocess.SubprocessError) as e:
        return None, f"could not be run: {e}"


def _executable(name, environ):
    """The full path of a CLI, from PATH. Never the bare name.

    On Windows a bare "claude" reaches CreateProcess, which does NOT apply
    PATHEXT, so it fails with WinError 2 even though `claude` is on PATH and runs
    from a shell -- measured on this machine, where the CLI is a .CMD shim.
    shutil.which applies PATHEXT, and its answer is what goes into argv.
    """
    return shutil.which(name, path=environ.get("PATH") or None)


def _claude_items(text):
    """(items, note) parsed out of `claude --help`'s --model text.

    Read from the CLI's own words rather than a remembered list. The sentence
    splits itself in two -- an alias for the latest model, or a model's full name
    -- so the quoted tokens before the words "full name" are the aliases and the
    ones after are versioned ids. Aliases come first because they are the stable
    contract; both are candidates, so a CLI that drops the alias sentence still
    resolves. Blind spot: if the help text is reworded so those two halves are
    not in that order, the alias list is over-inclusive -- which shows up in the
    record as a candidate that should not be there, never as a silent wrong pick.
    """
    lines = text.splitlines()
    start = None
    for i, line in enumerate(lines):
        if re.match(r"^\s+(-\w, )?--model\b", line):
            start = i
            break
    if start is None:
        return [], "the --model option is not in the help text"
    block = [lines[start]]
    for line in lines[start + 1:]:
        if re.match(r"^\s+(-\w, )?--[a-z]", line):
            break                    # the next option: this block has ended
        block.append(line)
    joined = " ".join(block)
    alias_part, sep, full_part = joined.partition("full name")
    aliases = re.findall(r"'([^']+)'", alias_part if sep else joined)
    fulls = re.findall(r"'([^']+)'", full_part)
    items = [{"name": a, "kind": "alias"} for a in aliases]
    items += [{"name": f, "kind": "full name",
               "detail": "a versioned id, not the alias the CLI recommends"}
              for f in fulls if f not in aliases]
    return items, f"{len(aliases)} alias(es) and {len(fulls)} full name(s) in the "\
                  f"--model text"


def _inventory(source, environ):
    """(ok, items, note) for one source, cached per environment.

    `items` is a list of {"name", "kind"} for the CLI sources and of
    {"name", "entry"} for the daemons, where entry is the daemon's own JSON
    record -- the resolver reads the vendor's fields rather than inventing a
    shape it would then have to keep in step with.
    """
    key = (source, environ.get(FIXTURE_ENV[source]),
           environ.get(ENDPOINT_ENV["ollama"]), environ.get(ENDPOINT_ENV["lmstudio"]),
           environ.get("PATH"), environ.get("WORKFLOW_BASH"))
    if key in _INVENTORY:
        return _INVENTORY[key]

    def keep(result, counted=True):
        _INVENTORY[key] = result
        if counted:
            DISCOVERY_CALLS[source] = DISCOVERY_CALLS.get(source, 0) + 1
        return result

    text, fixture_note = _read_fixture(source, environ)
    if fixture_note and text is None:
        return keep((False, [], fixture_note), counted=False)
    live = fixture_note is None
    where = fixture_note or "live"

    if source == "claude-help":
        if live:
            exe = _executable("claude", environ)
            if not exe:
                return keep((False, [], "the claude CLI is not on PATH"))
            proc = _run([exe, "--help"], environ, PROBE_TIMEOUT)
            if isinstance(proc, tuple):
                return keep((False, [], f"claude --help {proc[1]}"))
            if proc.returncode != 0:
                return keep((False, [], f"claude --help exited {proc.returncode}: "
                                        f"{(proc.stderr or '').strip()[:120]}"))
            text = proc.stdout
        items, note = _claude_items(text)
        if not items:
            return keep((False, [], f"claude --help named no models ({note})"))
        return keep((True, items, f"{len(items)} model name(s) from claude "
                                  f"--help ({where}), {note}"))

    if source == "codex-list":
        if live:
            bash = _bash(environ)
            if bash is None:
                return keep((False, [], "no bash that can read this tree, so "
                                        f"codex_models.sh cannot be run: "
                                        f"{_bash_why(environ)}"))
            script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                  "codex_models.sh").replace(os.sep, "/")
            proc = _run([bash, script, "--list"], environ, PROBE_TIMEOUT)
            if isinstance(proc, tuple):
                return keep((False, [], f"codex_models.sh {proc[1]}"))
            if proc.returncode != 0:
                return keep((False, [], f"codex_models.sh --list exited "
                                        f"{proc.returncode}: "
                                        f"{(proc.stderr or '').strip()[:160]}"))
            text = proc.stdout
        slugs = [ln.strip().split()[0] for ln in text.splitlines()
                 if ln.strip() and not ln.strip().startswith("#")]
        items = [{"name": s, "kind": "slug"} for s in slugs]
        if not items:
            return keep((False, [], "codex_models.sh --list printed no slugs"))
        return keep((True, items, f"{len(items)} slug(s) from codex_models.sh "
                                  f"--list ({where})"))

    if source in ("ollama-tags", "lmstudio-models"):
        engine = "ollama" if source == "ollama-tags" else "lmstudio"
        if engine == "ollama" and live:
            addr = _ollama_address(environ)
            if not addr["used"]:
                return keep((False, [], addr["why"]))
        url = _endpoint(environ, engine) + \
            ("/api/tags" if source == "ollama-tags" else "/v1/models")
        if live:
            try:
                text = _http_get(url, PROBE_TIMEOUT)
            except (urllib.error.URLError, OSError, ValueError) as e:
                return keep((False, [], f"{url} did not answer: {e}"))
        field = "models" if source == "ollama-tags" else "data"
        try:
            entries = json.loads(text).get(field) or []
        except (json.JSONDecodeError, AttributeError) as e:
            return keep((False, [], f"{url} did not return the expected JSON: {e}"))
        key_name = "name" if source == "ollama-tags" else "id"
        items = [{"name": e.get(key_name) or e.get("model"), "entry": e}
                 for e in entries if (e.get(key_name) or e.get("model"))]
        return keep((True, items, f"{len(items)} entr(ies) from {url} ({where})"))

    return keep((False, [], f"unknown source {source!r}"), counted=False)


# ---------------------------------------------------------------- candidates
def _candidate(target, backend, model, why, source, **extra):
    """One candidate row. The shape is fixed here so no builder invents its own."""
    row = {"target": target, "backend": backend, "model": model, "source": source,
           "endpoint": None, "cloud": False, "engine": None, "dialect": None,
           "price_key": None, "entry": None, "effort": None,
           "verdict": "candidate", "why": why}
    row.update(extra)
    return row


def _cli_candidates(source, hints, environ):
    """Ordered candidates for one CLI source, each with a why.

    With hints, every role name the tier asked for appears, named or not. A role
    name the CLI's help text does not mention stays a CANDIDATE marked unproven:
    that text is a list of examples, not an inventory, so its silence is not
    evidence a model is unavailable (haiku -- a real Claude model -- is absent
    from it). Only if NO hint is named by the help text does the vendor's own
    order take over as well, and the why says so, because a silent switch from
    "the role's model" to "whatever was first" is the same class of surprise as a
    silent tier fallback.
    """
    ok, inventory, note = _inventory(source, environ)
    backend = BACKEND_OF_SOURCE[source]
    if not ok:
        return [_candidate(f"{source}/*", backend, None, note, source,
                           verdict="rejected")], note

    def row(it, why, **extra):
        return _candidate(f"{source}/{it['name']}", backend, it["name"],
                          why + (f" [{it['detail']}]" if it.get("detail") else ""),
                          source, **extra)

    if not hints:
        return [row(it, "the vendor's own catalog order: this is its first entry"
                        if i == 0 else "offered by this CLI")
                for i, it in enumerate(inventory)], note

    # With hints, the tier is a CAPABILITY tier: only the names its role asked
    # for may be tried. A name the CLI offers and the role did not ask for is
    # rejected here and now -- quietly sliding from "the planner's model" to a
    # weaker one because the first failed is the same failure as a silent tier
    # fallback, one layer down.
    rows, taken = [], set()
    for hint in hints:
        hits = [it for it in inventory if _matches(it["name"], hint)]
        if not hits:
            # The help text does not name this role. That is NOT evidence the
            # model is unavailable: `claude --help` lists EXAMPLES, and haiku --
            # a real, working Claude model -- is missing from it. So the role
            # name stays a candidate, in role order, and the record says the one
            # true thing about it: nothing on this machine has named it, so it
            # is unproven until a smoke reply says otherwise.
            rows.append(_candidate(
                f"{source}/{hint} (role hint)", backend, hint,
                f"this tier's role wants {hint!r}, and this CLI's help text does "
                f"not name it. That text is a list of EXAMPLES, not an "
                f"inventory, so its silence is not evidence the model is "
                f"unavailable: this candidate is UNPROVEN, not rejected, and "
                f"only a smoke reply would settle it. The help text names: "
                + ", ".join(i["name"] for i in inventory[:8]),
                source, unlisted=True))
            continue
        for it in hits:
            taken.add(it["name"])
            rows.append(row(it, f"the role names {hint!r} and this CLI offers "
                                f"{it['name']!r} ({it['kind']})"))
    if taken:
        for it in inventory:
            if it["name"] not in taken:
                rows.append(row(it, f"offered by this CLI, but it is not one of "
                                    f"this tier's role names "
                                    f"({'/'.join(hints)})", verdict="rejected"))
    else:
        # No role name is named by the help text at all: the vendor's own order
        # is offered after them, and the why says that is what happened.
        for i, it in enumerate(inventory):
            rows.append(row(it, "the help text names none of this tier's role "
                                "names, so the vendor's own order is offered "
                                "after them: this is its first entry" if i == 0
                            else "the help text names none of this tier's role "
                                 "names, and this CLI offers it"))
    return rows, note


def _ollama_cloud_candidates(environ):
    """Cloud candidates: the daemon's entries that carry a remote_host.

    remote_host is the discriminator, and it is the daemon's OWN belief about
    where the bytes go -- not the name. The ":cloud" suffix holds on this machine
    and is still the weakest test available: a resolver keyed on it breaks
    silently the first time Ollama names a cloud model differently, in the
    direction of billing Scott for a call he thought was free.

    Order: what the preference file names first (references/tier-preferences.json,
    which is where the measured fitness order lives -- see its `_note`), and when
    it names nothing available, tool-capable first (an agent node needs tool
    calls) and then SMALLEST published parameter count as the fallback. Smallest
    is a deliberate, unglamorous fallback for a metered tier: this resolver has no
    price table yet and will not invent a capability score, and ranking by LARGEST
    would pick the 2.81T entry on this machine -- $3.00/$15.00 per million tokens
    -- as the default for every cloud node in every spec. An entry with no
    published size sorts last. The record says which of the two rules decided.
    """
    ok, inventory, note = _inventory("ollama-tags", environ)
    probe = _probe_text("ollama-tags", environ)
    if not ok:
        return [], [note], [probe]
    cloud = [it for it in inventory if (it["entry"] or {}).get("remote_host")]
    if not cloud:
        names = ", ".join(i["name"] for i in inventory[:6])
        return [], [f"no entry in the daemon's inventory has remote_host set "
                    f"({len(inventory)} entries examined, 0 cloud, "
                    f"{len(inventory)} local: {names})"], [probe]

    def rank(it):
        entry = it["entry"] or {}
        size = _parse_size((entry.get("details") or {}).get("parameter_size"))
        return ("tools" not in (entry.get("capabilities") or []), size is None,
                size or 0.0, it["name"])

    rows = []
    for it in sorted(cloud, key=rank):
        entry = it["entry"] or {}
        size = (entry.get("details") or {}).get("parameter_size")
        tools = "tools" in (entry.get("capabilities") or [])
        rows.append(_candidate(
            f"openai-compat/{it['name']}", "openai-compat", it["name"],
            f"listed by the daemon with remote_host={entry.get('remote_host')}, "
            f"parameter_size={size}, tools={'yes' if tools else 'no'}",
            "ollama-tags", endpoint=_endpoint(environ, "ollama"), cloud=True,
            engine="ollama", dialect="openai", entry=entry,
            price_key=entry.get("remote_model")))
    rows, problem = _preference_order(
        rows, "cloud", environ,
        fallback=("the daemon's own metadata decided the order: tool-capable "
                  "first, then the smallest published parameter count"))
    return rows, [note] + ([f"no cloud preference could be applied: {problem}"]
                           if problem else []), [probe]


def _local_engine_candidates(environ):
    """Local candidates: every engine, larger inventory first.

    routing's own selection rule, applied literally: count what each engine can
    reach and prefer the largest usable inventory. Ties break toward the engine
    whose models can actually be smoke-proved, then by name -- deterministic, so
    two engines cannot swap places between runs.

    Within an engine the resolver uses that engine's own order. LM Studio
    publishes id/object/owned_by and nothing else, so there is no size or
    capability metadata to rank by, and inventing a ranking from the model's NAME
    would be exactly the guess this whole file exists to avoid. A local entry
    whose id looks like an embedding model is rejected with a why: it is a name
    test, and the record says the endpoint published nothing that could confirm
    or refute it.
    """
    probes, engines, notes = [], [], []
    patterns, ex_path, ex_note = _local_excludes(environ)
    for source, engine in (("lmstudio-models", "lmstudio"),
                           ("ollama-tags", "ollama")):
        ok, inventory, note = _inventory(source, environ)
        probes.append(_probe_text(source, environ))
        if not ok:
            notes.append(note)
            continue
        if engine == "ollama":
            # The local half of the daemon's inventory: no remote_host, which is
            # the same discriminator the cloud tier reads, used the other way.
            total = len(inventory)
            inventory = [it for it in inventory
                         if not (it["entry"] or {}).get("remote_host")]
            notes[-1] = (f"{len(inventory)} local entr(ies) in the Ollama "
                         f"inventory" if inventory else
                         f"no local model in the Ollama inventory: all {total} "
                         f"entr(ies) there carry a remote_host, so they belong to "
                         f"the cloud tier, not this one")
            if not inventory:
                continue
        rows = []
        for i, it in enumerate(inventory):
            target = f"openai-compat/{it['name']}"
            hit = _excluded(it["name"], patterns)
            if hit:
                # Reported, never dropped: a model that disappears from the list
                # with no reason reads exactly like an engine that never served
                # it, and this one has a reason that somebody can go and read.
                rows.append(_candidate(
                    target, "openai-compat", it["name"],
                    f"excluded by {ex_path}:{hit[1]} (pattern {hit[0]!r}): this "
                    f"machine's exclude list says not to load it from a "
                    f"general-purpose local tier -- see the comment on that line",
                    source, endpoint=_endpoint(environ, engine), engine=engine,
                    dialect="auto", entry=it["entry"], verdict="rejected"))
                continue
            if engine == "lmstudio" and "embed" in (it["name"] or "").lower():
                rows.append(_candidate(
                    target, "openai-compat", it["name"],
                    "the id looks like an embedding model, and /v1/models "
                    "publishes no capability metadata that could confirm it",
                    source, endpoint=_endpoint(environ, engine), engine=engine,
                    dialect="auto", entry=it["entry"], verdict="rejected"))
                continue
            rows.append(_candidate(
                target, "openai-compat", it["name"],
                f"listed by {engine}: position {i + 1} of {len(inventory)} in "
                f"the order it serves them (that endpoint publishes no size or "
                f"capability metadata)", source,
                endpoint=_endpoint(environ, engine), engine=engine,
                dialect="auto", entry=it["entry"]))
        if engine != "ollama":
            notes.append(note)
        # "Usable" is the point of the rule -- a model this resolver just rejected
        # must not be what makes an engine look like the bigger inventory.
        usable = len([r for r in rows if r["verdict"] == "candidate"])
        engines.append({"count": usable, "engine": engine, "rows": rows})
    notes.append(ex_note)

    if not engines:
        return [], notes, probes
    # Largest usable inventory first; on a tie the engine whose models can be
    # smoke-proved (LM Studio never can be, by rule 7), then the engine's name,
    # so the winner never depends on dict order.
    engines.sort(key=lambda e: (-e["count"],
                                _smoke_policy("openai-compat",
                                              {"engine": e["engine"]})[0] == "never",
                                e["engine"]))
    best = engines[0]
    out = []
    for group in engines:
        for row in group["rows"]:
            row = dict(row)
            if group["engine"] != best["engine"]:
                row["verdict"] = "not tried"
                row["why"] += (f"; not tried: {best['engine']} listed "
                               f"{best['count']} model(s) and this engine "
                               f"{group['count']}")
            out.append(row)
    # The winning engine's count goes on its own first row, so the record explains
    # WHY the other engine's models were not tried rather than just saying so.
    for row in out:
        if row["engine"] == best["engine"] and row["verdict"] == "candidate":
            row["why"] = (f"{best['engine']} listed {best['count']} usable model(s), "
                          f"the largest local inventory here; " + row["why"])
            break
    out.sort(key=lambda r: 0 if r["verdict"] == "candidate" else 1)
    # Keep the engine's own order inside each verdict group.
    ordered, seen = [], set()
    for row in out:
        if row["target"] in seen:
            continue
        seen.add(row["target"])
        ordered.append(row)
    # The same preference file orders this tier, and the shipped one lists
    # nothing here on purpose: which local model is best is a fact about THIS
    # machine's memory and engine, so it belongs in your own copy. Empty, the
    # rule above decides and the record says so.
    ordered, problem = _preference_order(
        ordered, "local", environ,
        fallback=("the engine's own order decided, position by position as it "
                  "serves them"))
    if problem:
        notes.append(f"no local preference could be applied: {problem}")
    return ordered, notes, probes


def _candidates_for(tier, environ):
    if tier == "cloud":
        return _ollama_cloud_candidates(environ)
    if tier == "local":
        return _local_engine_candidates(environ)
    rows, notes, probes = [], [], []
    for source, hints in TIER_SOURCES[tier]:
        probes.append(_probe_text(source, environ))
        got, note = _cli_candidates(source, hints, environ)
        rows += got
        notes.append(note)
    rows, problem = _preference_order(
        rows, tier, environ,
        fallback=("the tier's role order decided (TIER_SOURCES), then the "
                  "vendor's own order"))
    if problem:
        notes.append(f"no {tier} preference could be applied: {problem}")
    return rows, notes, probes


# -------------------------------------------------------------------- smoke
def _smoke_policy(backend, candidate):
    """(mode, why) for one candidate's backend."""
    if backend == "openai-compat" and candidate.get("engine") == "lmstudio":
        return LMSTUDIO_SMOKE_NEVER
    return SMOKE_POLICY.get(backend, ("never", f"no smoke probe is defined for "
                                               f"backend {backend!r}"))


def _smoke_argv(backend, model, exe=None):
    """The argv that proves a backend answers, built but not run.

    Split out from running it so the shape can be checked without sending
    anything: for Claude and Codex this argv is only ever executed when a human
    passes --smoke-paid, because it bills a subscription. The prompt and the
    model are separate argv elements -- never an interpolated command line, which
    is the bug class this repo's own shell scripts were bitten by three times.
    """
    if backend == "claude":
        return [exe or "claude", "-p", SMOKE_PROMPT, "--model", model]
    if backend == "codex":
        return [exe or "codex", "exec", "--skip-git-repo-check",
                "-c", 'sandbox_mode="read-only"', "-m", model, SMOKE_PROMPT]
    raise UsageError(f"no smoke command is defined for backend {backend!r}")


def _smoke_paid(backend, model, environ):
    """Smoke a subscription-billed CLI. Only --smoke-paid reaches this."""
    exe = _executable(backend, environ)
    if not exe:
        return False, f"the {backend} CLI is not on PATH, so it cannot be proved"
    proc = _run(_smoke_argv(backend, model, exe=exe), environ, SMOKE_TIMEOUT)
    if isinstance(proc, tuple):
        return False, f"the {backend} smoke call {proc[1]}"
    reply = (proc.stdout or "").strip()
    if proc.returncode != 0:
        return False, (f"{backend} exited {proc.returncode}: "
                       f"{(proc.stderr or '').strip()[:140]}")
    if "OK" not in reply:
        return False, f"the reply did not contain OK: {reply[:80]!r}"
    return True, f"{backend} answered {reply[:40]!r}"


def _smoke_local(endpoint, model, dialect, environ):
    """One-word smoke through the product's OWN script, never a second caller.

    scripts/call_local.sh already carries the dialect probe, the timeout and the
    receipt, and is tested against mock servers; a resolver that re-implemented
    the call would be a third copy of that logic to keep in step. The receipt is
    on stderr and is deliberately not parsed here -- U6 owns cost.
    """
    bash = _bash(environ)
    if bash is None:
        return False, ("no bash that can read this tree, so scripts/call_local.sh "
                       f"cannot be run: {_bash_why(environ)}")
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "call_local.sh").replace(os.sep, "/")
    env2 = dict(environ)
    env2["CALL_LOCAL_DIALECT"] = dialect
    proc = _run([bash, script, endpoint, model, SMOKE_PROMPT,
                 str(SMOKE_MAX_TOKENS)], env2, SMOKE_TIMEOUT)
    if isinstance(proc, tuple):
        return False, f"call_local.sh {proc[1]}"
    reply = (proc.stdout or "").strip()
    if proc.returncode != 0:
        return False, (f"call_local.sh exited {proc.returncode}: "
                       f"{(proc.stderr or '').strip()[:140]}")
    if "OK" not in reply:
        return False, f"the reply did not contain OK: {reply[:80]!r}"
    return True, f"call_local.sh got {reply[:40]!r}"


def _smoke(candidate, environ, smoke, paid):
    """(proved, evidence, why) for one candidate.

    Four outcomes, and the differences between the last three are the whole point:
      smoke-reply  it answered this process.
      listing      no probe was sent, by policy or by --no-smoke, and the record
                   says which. The candidate is taken on the vendor's word --
                   which is only honest when a vendor listing NAMED it.
      unproven     no probe was sent and no listing named it either: a role name
                   the CLI's help text never mentions. Nothing on this machine
                   has said this model exists, and nothing has said it does not.
      smoke-failed a probe WAS sent and it did not answer. The candidate is
                   rejected -- this is routing's own rule, that a model listed in
                   /api/tags which cannot answer "OK" is not available.
    """
    backend = candidate.get("backend")
    mode, why_mode = _smoke_policy(backend, candidate)
    # A name no listing on this machine has named. It resolves, but never as
    # `listing`: that would be the vendor's word for a name the vendor never said.
    unlisted = bool(candidate.get("unlisted"))
    if not smoke:
        return False, "smoke-off", (
            "the smoke probe is off (--no-smoke), and no inventory on this "
            "machine named it either, so nothing here has said this model "
            "exists or that it does not" if unlisted else
            "the smoke probe is off (--no-smoke), so this is the inventory's "
            "answer and not a reply")
    if mode == "never":
        return False, "listing", why_mode
    if mode == "paid" and not paid:
        if unlisted:
            return False, "unproven", (
                "no probe was sent (a smoke call bills a subscription, and "
                "--smoke-paid was not given) and no listing on this machine "
                "names it, so it stays unproven rather than being taken on the "
                "vendor's word")
        return False, "listing", why_mode
    if backend == "openai-compat":
        ok, why = _smoke_local(candidate["endpoint"], candidate["model"],
                               candidate.get("dialect") or "auto", environ)
    else:
        ok, why = _smoke_paid(backend, candidate["model"], environ)
    if ok:
        # The why names the probe, not just its result: a record is read months
        # later, next to a bill, and "call_local.sh got 'OK'" alone does not say
        # that a smoke call was what produced it.
        return True, "smoke-reply", f"the smoke probe answered: {why}"
    return False, "smoke-failed", f"the smoke probe failed: {why}"


# ------------------------------------------------------------ the resolution
def _meter(backend, endpoint, cloud, environ):
    """Whose meter this spends. Named, never guessed at.

    A meter is the thing the whole feature is for, so an unrecognised endpoint
    reports `unknown` rather than the nearest plausible answer.
    """
    if backend == "claude":
        return "claude-usage"
    if backend == "codex":
        return "chatgpt-usage"
    if backend == "openai-compat":
        if _same_endpoint(endpoint, _endpoint(environ, "ollama")):
            return "ollama-credit" if cloud else "free-local"
        if _same_endpoint(endpoint, _endpoint(environ, "lmstudio")):
            return "free-local"
        return "unknown"
    return "unknown"


def _parse_override(tier, environ):
    """(fields, None) for this tier's override, or (None, None) if it is unset.

    Raises UsageError for anything malformed, so the CLI can validate ALL five
    before probing: a typo in an environment variable must not cost a smoke call.
    """
    var = f"WORKFLOW_TIER_{tier.upper()}"
    raw = environ.get(var)
    if raw is None:
        return None, var
    if not raw.strip():
        raise UsageError(f"{var} is set but empty. Unset it, or give it a target, "
                         f"for example {var}=backend=claude,model=opus")
    fields = {}
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise UsageError(f"{var} has a part with no '=': {part!r}. The form is "
                             f"key=value pairs: backend=...,model=...,endpoint=...")
        key, _, value = part.partition("=")
        key, value = key.strip().lower(), value.strip()
        if key not in ("backend", "model", "endpoint"):
            raise UsageError(f"{var} has an unknown key {key!r}. Accepted keys: "
                             f"backend, model, endpoint")
        fields[key] = value
    if not fields.get("backend"):
        raise UsageError(f"{var} must name a backend, for example "
                         f"{var}=backend=claude,model=opus")
    if not fields.get("model"):
        raise UsageError(f"{var} must name a model as well as a backend")
    if fields["backend"] == "openai-compat" and not fields.get("endpoint"):
        raise UsageError(f"{var} uses the openai-compat backend, which needs an "
                         f"endpoint: endpoint=http://127.0.0.1:11434")
    return fields, var


def _override_candidate(tier, fields, environ):
    """The single candidate an override names, verified against the inventory.

    Verified, not trusted: the model has to be one the machine can actually see
    for that backend. An override naming something the CLI does not offer is
    reported with what IS offered, because an override is meant to be a
    deliberate choice from what exists, and because accepting an unverifiable
    target would make --no-smoke a way to route at a model that is not there.
    """
    backend, model = fields["backend"], fields["model"]
    var = f"WORKFLOW_TIER_{tier.upper()}"
    endpoint = fields.get("endpoint")
    if backend == "openai-compat":
        engine = ("ollama" if _same_endpoint(endpoint, _endpoint(environ, "ollama"))
                  else "lmstudio" if _same_endpoint(endpoint, _endpoint(environ, "lmstudio"))
                  else None)
    else:
        engine = None
    source = {"claude": "claude-help", "codex": "codex-list"}.get(backend)
    if engine:
        source = "ollama-tags" if engine == "ollama" else "lmstudio-models"
    why = f"named by {var}, which is the only candidate this tier has while it is set"

    if source is None:
        # An endpoint no inventory covers (Antigravity, Zen, anything else). Not
        # an error -- the override is the escape hatch -- but nothing here can
        # confirm it and the meter will say `unknown` rather than pretend.
        return _candidate(f"{backend}/{model}", backend, model,
                          why + "; no inventory covers this endpoint, so the "
                                "override is taken as given and nothing here "
                                "proves it", "override", endpoint=endpoint,
                          dialect="auto" if backend == "openai-compat" else None,
                          cloud=False)

    ok, inventory, note = _inventory(source, environ)
    if not ok:
        return _candidate(f"{backend}/{model}", backend, model,
                          why + f"; it could not be checked: {note}",
                          source or "override",
                          endpoint=endpoint, dialect="openai", verdict="rejected")
    hits = [it for it in inventory if _matches(it["name"], model)]
    if not hits:
        return _candidate(
            f"{backend}/{model}", backend, model,
            why + f"; and that is not among the {len(inventory)} name(s) {source} "
                  f"offers: " + ", ".join(i["name"] for i in inventory[:8]),
            source or "override", endpoint=endpoint, dialect="openai",
            verdict="rejected")
    entry = hits[0].get("entry") or {}
    cloud = bool(entry.get("remote_host"))
    return _candidate(f"{backend}/{model}", backend, model,
                      why + f"; and {source} lists it "
                            f"({hits[0].get('kind', 'entry')})",
                      source or "override", endpoint=endpoint or
                      (_endpoint(environ, engine) if engine else None),
                      dialect="openai" if backend == "openai-compat" else None,
                      cloud=cloud, engine=engine, entry=entry or None,
                      price_key=entry.get("remote_model"))


def resolve_tier(tier, environ=None, smoke=True, paid=False):
    """The record for one tier. Cached per environment."""
    if tier not in TIERS:
        raise UsageError(f"unknown tier {tier!r}; the five are " + ", ".join(TIERS))
    if environ is None:
        environ = os.environ
    key = (tier, _env_key(environ, smoke, paid))
    if key in _RESOLVED:
        return _RESOLVED[key]

    fields, var = _parse_override(tier, environ)
    candidates, notes, probes = [], [], []
    if fields:
        candidates = [_override_candidate(tier, fields, environ)]
        # No discovery: an override is the only candidate, and probing the
        # machine for alternatives it will not use would be the opposite of that.
        probes = [f"{var} (no discovery was run: an override is the only "
                  f"candidate)"]
        notes = []
    else:
        candidates, notes, probes = _candidates_for(tier, environ)

    # Prove in order and stop at the first candidate that answers. A candidate
    # whose smoke was SENT and failed is rejected and the next one is tried; one
    # whose smoke was skipped by policy resolves on the listing, with proved=false
    # saying so. That difference is the whole point of the record.
    winner, winner_why, winner_source = None, None, None
    for cand in candidates:
        if cand["verdict"] == "rejected":
            continue
        if not cand["model"]:
            cand["verdict"] = "rejected"
            cand["why"] += "; rejected: it names no model"
            continue
        if cand["backend"] == "openai-compat" and not cand["endpoint"]:
            cand["verdict"] = "rejected"
            cand["why"] += "; rejected: an openai-compat target needs an endpoint"
            continue
        proved, evidence, why = _smoke(cand, environ, smoke, paid)
        cand["proved"], cand["evidence"] = proved, evidence
        cand["why"] += f"; {why}"
        if evidence == "smoke-failed":
            cand["verdict"] = "rejected"
            continue
        winner, winner_why, winner_source = cand, why, cand["source"]
        break

    record = {"tier": tier, "override": bool(fields), "refused": False,
              "backend": None, "model": None, "endpoint": None, "dialect": None,
              "meter": None, "price_key": None, "effort": None, "proved": False,
              "evidence": None,
              "source": None, "why": "", "candidates": [], "probes": probes,
              # Every source's note, kept even when the tier resolves: an engine
              # with nothing usable is part of the answer (this machine's Ollama
              # inventory is 100% cloud, so the local tier's Ollama half is
              # empty), and a record that dropped that would be describing a
              # different machine.
              "notes": [n for n in notes if n], "not_proved": []}

    if winner is not None:
        for cand in candidates:
            if cand is winner:
                cand["verdict"] = "resolved"
            elif cand["verdict"] == "candidate":
                cand["verdict"] = "not tried"
                cand["why"] += (f"; not tried: {winner['target']} resolved first")
        record.update({
            "backend": winner["backend"], "model": winner["model"],
            "endpoint": winner["endpoint"], "dialect": winner["dialect"],
            "price_key": winner["price_key"], "effort": winner.get("effort"),
            "proved": winner["proved"],
            "evidence": winner["evidence"],
            "source": _where(winner_source, environ),
            "meter": _meter(winner["backend"], winner["endpoint"],
                            winner["cloud"], environ),
        })
        record["why"] = _explain(record, winner, winner_why, bool(fields), environ)
        record["not_proved"] = _record_not_proved(record, winner_why)
    else:
        record["refused"] = True
        if fields:
            record["missing"] = ("the override names "
                                 f"{fields['backend']}/{fields['model']}, and it "
                                 "could not be reached: "
                                 + "; ".join(c["why"] for c in candidates))
        else:
            record["missing"] = "; ".join([n for n in notes if n]) or \
                f"no candidate was available for the {tier} tier"
        record["why"] = (f"the {tier} tier is empty on this machine. Refused "
                         f"rather than falling through to another tier: a silent "
                         f"fall spends a different meter and looks like success.")
        record["fix"] = _fix(tier, environ)
        record["not_proved"] = [f"nothing: the {tier} tier resolved nothing, so "
                                f"there is no resolution to trust."]

    if tier in ("cloud", "local") and not fields:
        addr = _ollama_address(environ)
        record["ollama_address"] = {"used": addr["used"], "mode": addr["mode"],
                                    "tried": addr["tried"], "why": addr["why"]}
        if addr["mode"] == "live":
            record["notes"].append("ollama address: " + addr["why"])
    record["candidates"] = candidates
    _RESOLVED[key] = record
    return record


def _explain(record, winner, smoke_why, is_override, environ):
    if is_override:
        first = f"{winner['target']} was named by WORKFLOW_TIER_"\
                f"{record['tier'].upper()}, which is the only candidate this "\
                f"tier has while it is set"
    elif winner["engine"] == "lmstudio":
        first = ("lmstudio listed the largest usable local inventory of the "
                 "engines on this machine")
    elif winner["source"] == "ollama-tags" and winner["cloud"]:
        first = ("the daemon's own inventory lists this with a remote_host, so "
                 "the bytes go to somebody else's hardware")
    elif winner["source"] == "ollama-tags":
        first = ("the daemon's inventory lists this with no remote_host, so it "
                 "runs on this machine")
    else:
        first = (f"{winner['backend']} was reached through its own CLI listing "
                 f"on this machine ({_where(winner['source'], environ)})")
    # How the winner was chosen among this tier's candidates, whenever the file
    # had anything to say about it -- or, when it had nothing that applied, the
    # name of the rule that decided instead. A default chosen silently is the
    # defect the preference file exists to fix, so it is never left implicit.
    parts = [first]
    if winner.get("preference_why"):
        parts.append(winner["preference_why"])
    parts.append(smoke_why)
    return "; ".join(parts)


def _record_not_proved(record, smoke_why):
    out = []
    if record["evidence"] != "smoke-reply":
        out.append(f"that {record['backend']}/{record['model']} answers at all: "
                   f"{smoke_why}")
    else:
        out.append(f"that {record['backend']}/{record['model']} will keep "
                   "answering: one reply now is not a promise about the next call")
    out.append("that this is the right model for the work: the default comes from "
               "the preference file's order -- a claim with a source and a date -- "
               "or, where it names nothing available, from the inventory's "
               "metadata and the vendor's order. Neither is a benchmark run here.")
    return out


def _fix(tier, environ):
    """The one-line ask, in routing's own words: what is missing and how to get it."""
    if tier == "cloud":
        return ("pull a cloud model (ollama pull <name>:cloud), or name one "
                "yourself: WORKFLOW_TIER_CLOUD=backend=openai-compat,"
                "model=<name>,endpoint=" + _endpoint(environ, "ollama"))
    if tier == "local":
        return ("start LM Studio with a model available, or pull a local Ollama "
                "model (ollama pull llama3.2), or name one yourself: "
                "WORKFLOW_TIER_LOCAL=backend=openai-compat,model=<name>,"
                "endpoint=" + _endpoint(environ, "lmstudio"))
    if tier == "implementer":
        return ("install and log in to the claude CLI, or name a target yourself: "
                "WORKFLOW_TIER_IMPLEMENTER=backend=claude,model=sonnet")
    return (f"install and log in to the CLI this tier wants (Codex: npm i -g "
            f"@openai/codex; Claude: the claude CLI), or name a target yourself: "
            f"WORKFLOW_TIER_{tier.upper()}=backend=claude,model=opus")


# ------------------------------------------------------------------ rendering
def _text(record):
    if record["refused"]:
        head = f"{record['tier']} -> REFUSED"
    else:
        head = (f"{record['tier']} -> {record['backend']}/{record['model']}  "
                f"[{record['meter']}]  "
                f"proved={'yes' if record['proved'] else 'no'} "
                f"({record['evidence']}, {record['source']})")
    lines = [head, f"  why: {record['why']}"]
    if record["refused"]:
        lines.append("  probe:   " + "; ".join(record["probes"]))
        lines.append(f"  missing: {record['missing']}")
        lines.append(f"  fix:     {record['fix']}")
    else:
        for key in ("endpoint", "dialect", "price_key", "effort"):
            if record.get(key):
                lines.append(f"  {key}: {record[key]}")
    if record["candidates"]:
        lines.append("  candidates:")
        for c in record["candidates"]:
            lines.append(f"    {c['target']:<46} {c['verdict']:<9} {c['why']}")
    else:
        lines.append("  candidates: none -- nothing was available to try")
    for line in record["not_proved"]:
        lines.append(f"  does not prove: {line}")
    return "\n".join(lines)


def _document(records, environ, smoke, paid):
    return {
        "generator": "routing/scripts/tier_resolve.py",
        "python": sys.version.split()[0],
        "platform": sys.platform,
        "smoke": "all" if (smoke and paid) else ("free-only" if smoke else "off"),
        "overrides": {f"WORKFLOW_TIER_{t.upper()}":
                      environ[f"WORKFLOW_TIER_{t.upper()}"] for t in TIERS
                      if environ.get(f"WORKFLOW_TIER_{t.upper()}")},
        "tiers": records,
        "not_proved": list(NOT_PROVED),
    }


def _parse_args(argv):
    ap = argparse.ArgumentParser(
        description=__doc__.split("Environment variables")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""environment:
  WORKFLOW_TIER_<NAME>   backend=...,model=...,endpoint=...  (see below)
  TIER_FIXTURE_CLAUDE_HELP / _CODEX_LIST / _OLLAMA_TAGS / _LMSTUDIO_MODELS
                         read that source from a file instead of probing it
  TIER_OLLAMA_BASE       explicit Ollama address, the only candidate when set;
                         default: try http://127.0.0.1:11434 then
                         http://[::1]:11434, accepting one only if it answers
                         as Ollama (/api/version or /api/tags)
  TIER_LMSTUDIO_BASE     default http://127.0.0.1:1234
  TIER_PREFERENCES       the per-tier preference file, default
                         references/tier-preferences.json (an order, not an
                         inventory; edit your copy, it only reorders what
                         discovery found)
  TIER_LOCAL_EXCLUDES    the per-machine local-model exclude list, default
                         references/local-excludes (one glob per line; a model
                         it matches is rejected for the local tier and the
                         record names the file and the line)
  WORKFLOW_BASH          the bash used to run scripts/call_local.sh

the override, one per tier, and the only candidate when it is set:
  WORKFLOW_TIER_PLANNER=backend=claude,model=opus
  WORKFLOW_TIER_CLOUD=backend=openai-compat,model=gpt-oss:20b-cloud,endpoint=http://127.0.0.1:11434
  comma-separated key=value pairs, because model names and URLs both contain
  colons and any split on ":" would be a guess; keys: backend (required),
  model (required), endpoint (required for openai-compat)

exit: 0 every requested tier resolved, 1 a tier refused (named, with its fix),
      2 the command line or an override was malformed
""")
    ap.add_argument("--tier", default="all",
                    help="planner, implementer, worker, cloud, local, or all (default: all)")
    ap.add_argument("--json", action="store_true",
                    help="print one JSON document and nothing else on stdout")
    ap.add_argument("--no-smoke", action="store_true",
                    help="send no one-word smoke probe: resolve from listings "
                         "only, for offline use")
    ap.add_argument("--smoke-paid", action="store_true",
                    help="also smoke-probe Claude and Codex, which bill a "
                         "subscription (off by default, and never implied)")
    return ap.parse_args(argv)


def main(argv=None):
    args = _parse_args(sys.argv[1:] if argv is None else argv)
    environ = os.environ
    if args.tier != "all" and args.tier not in TIERS:
        print(f"tier_resolve: unknown --tier {args.tier!r}. The five are "
              + ", ".join(TIERS) + ", or all.", file=sys.stderr)
        return 2
    tiers = list(TIERS) if args.tier == "all" else [args.tier]
    try:
        for tier in tiers:                    # validate before any probe
            _parse_override(tier, environ)
        if "local" in tiers:
            _local_excludes(environ)          # a bad exclude path is a usage
                                              # error too, and must not cost a
                                              # probe (or a smoke call) either
        records = {t: resolve_tier(t, environ=environ, smoke=not args.no_smoke,
                                   paid=args.smoke_paid) for t in tiers}
    except UsageError as e:
        print(f"tier_resolve: {e}", file=sys.stderr)
        return 2

    refused = [t for t, r in records.items() if r["refused"]]
    if args.json:
        json.dump(_document(records, environ, not args.no_smoke, args.smoke_paid),
                  sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        print(f"tier_resolve: {len(records)} tier(s), {len(refused)} refused, "
              f"smoke={'on' if not args.no_smoke else 'off'}"
              + (", paid smokes allowed" if args.smoke_paid else ""))
        for tier in tiers:
            print()
            print(_text(records[tier]))
        print()
        print("what this does not prove:")
        for line in NOT_PROVED:
            print(f"  - {line}")
        if refused:
            print()
            print("refused: " + ", ".join(refused) + " -- each refusal above "
                  "names the probe it tried and the one-line fix. Nothing fell "
                  "through to another tier.")
    return 1 if refused else 0


if __name__ == "__main__":
    sys.exit(main())
