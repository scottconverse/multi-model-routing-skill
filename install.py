#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Scott Converse
"""Install the multi-model-routing skill into one or more agent harnesses.

Copies this repo's skill files into each target's skills directory, creates the
per-machine files (local-notes.md, local-excludes) from their templates if
missing, and never overwrites one that already exists -- those files hold your
hardware, your account facts and the model ids this machine must not offer.

Usage:
    python3 install.py                 # auto-detect and install everywhere found
    python3 install.py --app claude    # just Claude Code / Cowork
    python3 install.py --app codex     # just Codex / ChatGPT
    python3 install.py --app antigravity
    python3 install.py --app dsh       # just DeepSeek Harness
    python3 install.py --project .     # into ./.claude/skills for one project
    python3 install.py --skills-dir D  # into D/multi-model-routing, whatever D is
    python3 install.py --list          # show what would happen, change nothing
    python3 install.py --uninstall     # remove it, preserving your per-machine files
"""
import argparse
import os
import pathlib
import shutil
import sys

SKILL_NAME = "multi-model-routing"
SRC = pathlib.Path(__file__).resolve().parent

# Where this skill lives INSIDE its git repository, relative to the repository root.
# "" means the skill IS the repo (its own checkout). A larger repo that carries the skill
# in a subdirectory declares that directory here (for example "routing"). The repo-wide
# guards in tests/test_install.py -- cp437-safe string literals and the PAYLOAD/NOT_SHIPPED
# roster -- own exactly this subtree and nothing outside it: a change of SCOPE, never of
# STRENGTH. Declared once, here, because PAYLOAD and NOT_SHIPPED paths are relative to the
# same directory. Do not list exceptions for files outside the subtree; move the root.
REPO_SUBTREE = "routing"

# Files that make up the installed skill. The per-machine files in PER_MACHINE
# below are deliberately absent: each describes one machine, is generated from
# its .example, and is never shipped.
PAYLOAD = [
    "SKILL.md",
    "README.md",
    "LICENSE",
    "install.py",                      # so an install can remove itself
    ".claude-plugin/plugin.json",      # marketplace metadata; shipped for the same
                                       # reason WorkflowWright ships its own copy
    "agents/openai.yaml",              # Codex metadata; harmless in the others
    "docs/MANUAL.md",                  # the human doc belongs WITH the install
    "docs/evidence/ollama-cloud-coding-2026-09-23.md",
                                       # the measurement the shipped cloud-tier
                                       # preference order is sourced from: a claim
                                       # whose source cannot be read is a claim
                                       # with no source, and the preference file
                                       # cites this file by path
    "scripts/call_local.sh",
    "scripts/benchmarks.sh",
    "scripts/codex_models.sh",
    "scripts/tier_resolve.py",         # the four-tier resolver; WorkflowWright's
                                       # scaffolder calls it when a spec uses `tier`
    "references/tier-preferences.json",  # the per-tier preference ORDER the
                                       # resolver reads: shipped, dated, editable,
                                       # and an order rather than an inventory
    "tests/test_call_local.py",        # lets a user verify their own install
    "tests/test_install.py",
    "tests/test_benchmarks.py",
    "tests/test_codex_models.py",
    "references/backend-calls.md",
    "tests/test_tier_resolve.py",     # the resolver's own checks, on the captures
    "tests/test_docs_truth.py",        # checks the shipped documents against
                                       # each other and against the captures:
                                       # one version, a description inside the
                                       # platform's cap, every script SKILL.md
                                       # names actually shipped, and every
                                       # model id in prose backed by evidence
    "tests/fixtures/claude-help.txt",        # committed so an install can run
    "tests/fixtures/codex-models-list.txt",  # that suite with no daemon up and no
    "tests/fixtures/ollama-tags.json",       # network: six captures from one real
    "tests/fixtures/lmstudio-models.json",   # machine, plus two derived fixtures
    "tests/fixtures/ollama-tags-local-only.json",    # that document themselves in
    "tests/fixtures/ollama-tags-unnamed-cloud.json", # their own _note key
    "tests/fixtures/agy-models-list.txt",      # the two listings the docs' own
    "tests/fixtures/opencode-zen-models.json",  # model names are checked against
                                       # (agy models, and Zen's /v1/models), so
                                       # the docs-truth suite can run offline
    "tests/bash_for_tests.py",         # all five import it, so an install needs it
    "references/benchmarks.md",
    "references/codex.md",
    "references/cross-agent.md",
    "references/discovery-and-model-choice.md",
    "references/local-backends.md",
    "references/local-notes.example.md",
    "references/routing-lessons.md",
    "references/local-excludes.example",  # the local tier's per-machine
                                       # exclude list; the copy you edit is
                                       # untracked, and this template ships
                                       # with every line commented out so
                                       # installing it excludes nothing
]

# Per-machine files: shipped as a .example, generated beside it on install, then
# yours. Never overwritten, never pruned, and preserved (numbered, never over an
# existing backup) on uninstall. Each one describes a single machine --
# local-notes.md holds its hardware and account facts, local-excludes names the
# model ids it must not offer -- so shipping either would put that machine's
# facts and model names in the product.
PER_MACHINE = [
    ("references/local-notes.md", "references/local-notes.example.md"),
    ("references/local-excludes", "references/local-excludes.example"),
]

# Tracked files deliberately NOT shipped, listed so the drift test can tell
# "decided against" apart from "forgotten". These document the repo for people
# working ON it; they are noise inside an install.
# A trailing "/" excludes a whole directory. Prefer that to naming files:
# listing a literal (worse, a DATED) filename means the next file added there
# fails the drift guard and forces an unrelated edit here. That by-name habit
# has already cost this repo three times -- the exec-bit guard, shellcheck, and
# an audit report -- so exclusions are patterns now, not names.
NOT_SHIPPED = [
    "CHANGELOG.md",                    # repo history, not skill behaviour
    "CONTRIBUTING.md",                 # for contributors, not users
    "docs/DISCUSSIONS_SEED.md",        # GitHub Discussions material
    "docs/audits/",                    # records of review, however many
    "docs/plans/",                     # planning history, not skill behaviour
    "docs/index.html",                 # the landing page, published via Pages
    "docs/.nojekyll",                  # Pages build hint
    ".gitignore",                      # repo hygiene; an install is not a repo
    ".gitattributes",                  # ditto -- LF pinning matters in the repo
    ".github/workflows/",              # CI belongs to the repo, not an install
]


def is_excluded(rel_path):
    """True if rel_path is covered by NOT_SHIPPED.

    Exact match, or inside a directory entry (one ending in "/"). Shared with
    the drift test so the guard and the exclusion list can never disagree about
    what "excluded" means.
    """
    rel = rel_path.replace("\\", "/")
    for entry in NOT_SHIPPED:
        if entry.endswith("/"):
            if rel.startswith(entry):
                return True
        elif rel == entry:
            return True
    return False

# Directories that mark a working copy under version control. Uninstalling one
# of these would take the history with it, and the documented Claude Code
# install IS the git checkout, so the SKILL.md guard alone does not catch it.
VCS_MARKERS = (".git", ".hg", ".svn")

# Codex keeps its bundled skills under ~/.codex/skills/.system/ and user skills
# directly in ~/.codex/skills/, the same one-directory-per-skill shape the other
# two use. It additionally reads agents/openai.yaml, which PAYLOAD now ships.
#
# DeepSeek Harness reads $DSH_HOME/skills falling back to ~/.dsh/skills -- the
# two roots its own skill provider resolves, named in that package's README.
# Its home is the one here that a variable decides, because DSH's launcher sets
# it; the other three read a fixed ~ path. Resolved once, at import, so what
# this file prints is the directory the harness will read.
TARGETS = {
    "claude": pathlib.Path.home() / ".claude" / "skills",
    "codex": pathlib.Path.home() / ".codex" / "skills",
    "antigravity": pathlib.Path.home() / ".gemini" / "config" / "skills",
    "dsh": pathlib.Path(os.environ.get("DSH_HOME") or pathlib.Path.home() / ".dsh")
           / "skills",
}


def detect():
    """A harness counts as present only if its skills directory's parent exists."""
    found = []
    for name, skills_dir in TARGETS.items():
        if skills_dir.exists() or skills_dir.parent.exists():
            found.append(name)
    return found


def install(dest_root, dry_run=False):
    """Returns (dest, actions, missing). `missing` is every PAYLOAD entry the source lacks.

    A caller that ignores `missing` and reports success anyway is exactly the defect this
    return value exists to prevent: an installed copy missing scripts/call_local.sh (its own
    SKILL.md names it 5 times) used to print "MISSING in source, skipped" and still exit 0.
    PAYLOAD lists what this skill IS; a source tree that cannot supply an entry is not a
    partial success, it is a broken install, and main() below now refuses to call it one.
    """
    dest = dest_root / SKILL_NAME
    actions = []
    missing = []
    for rel in PAYLOAD:
        src = SRC / rel
        if not src.is_file():
            actions.append(f"  MISSING in source, skipped: {rel}")
            missing.append(rel)
            continue
        tgt = dest / rel
        actions.append(f"  {'would copy' if dry_run else 'copied'}: {rel}")
        if not dry_run:
            tgt.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, tgt)
            if rel.endswith(".sh"):
                os.chmod(tgt, 0o755)

    # Prune anything left from an older version, so a file renamed between
    # releases stops lingering where the agent might still read it. Never
    # touches local-notes.md (yours).
    #
    # NEVER prune inside a working copy. The documented personal install IS the
    # git checkout, and everything tracked-but-not-in-PAYLOAD lives there:
    # .gitignore, .gitattributes, .github/workflows/, docs/index.html, the
    # changelog. Skipping only paths under .git/ was not enough -- those files
    # sit beside it, not inside it. Pruning is for copied installs; in a
    # checkout, git already does this job.
    if dest.exists():
        checkout = next((m for m in VCS_MARKERS if (dest / m).exists()), None)
        if checkout:
            actions.append(f"  skipped pruning: {checkout}/ is present, so this is a"
                           " working copy and git manages stale files here")
        else:
            keep = {(dest / rel).resolve() for rel in PAYLOAD}
            keep |= {(dest / rel).resolve() for rel, _ in PER_MACHINE}
            for path in sorted(dest.rglob("*")):
                if not path.is_file():
                    continue
                if path.resolve() in keep:
                    continue
                actions.append(f"  {'would prune' if dry_run else 'pruned'} stale: "
                               f"{path.relative_to(dest).as_posix()}")
                if not dry_run:
                    path.unlink()

    for rel, tmpl_rel in PER_MACHINE:
        mine = dest / rel
        name = pathlib.Path(rel).name
        if mine.exists():
            actions.append(f"  {name} already exists - left untouched (it's yours)")
        elif dry_run:
            actions.append(f"  would create {name} from the template")
        elif (dest / tmpl_rel).is_file():
            shutil.copy2(dest / tmpl_rel, mine)
            actions.append(f"  created {name} from the template")

    return dest, actions, missing


def _backup_path(dest_root, rel):
    """The next free numbered backup path for one per-machine file.

    Never overwrite an existing backup: install -> uninstall -> install ->
    uninstall would otherwise put the freshly templated file on top of the
    backup holding every machine fact learned so far, which is data loss inside
    the feature meant to prevent it.
    """
    name = pathlib.Path(rel).name
    ext = pathlib.Path(rel).suffix
    stem = name[: -len(ext)] if ext else name
    keep = dest_root / f"{SKILL_NAME}.{stem}.backup{ext}"
    n = 2
    while keep.exists():
        keep = dest_root / f"{SKILL_NAME}.{stem}.backup.{n}{ext}"
        n += 1
    return keep


# Records whether each uninstall target was actually removed, so the closing
# message can't claim "Uninstalled" after refusing to touch anything.
REMOVED = []


def uninstall(dest_root, dry_run=False):
    """Remove the installed skill, preserving the user's per-machine files.

    Refuses to delete a directory that doesn't look like this skill, so a
    mistyped --project can't take out something unrelated.
    """
    dest = dest_root / SKILL_NAME
    actions = []
    if not dest.exists():
        REMOVED.append(False)
        return dest, ["  not installed here - nothing to do"]

    if not (dest / "SKILL.md").is_file():
        REMOVED.append(False)
        return dest, ["  REFUSED: no SKILL.md here, so this isn't the skill. "
                      "Nothing deleted."]

    # The documented personal install is a git clone, so it has BOTH a SKILL.md
    # and a .git. Deleting it would take unpushed history with it — on POSIX
    # silently, on Windows by dying partway through on git's read-only objects
    # and leaving a half-removed tree. Refuse, and say why.
    found_vcs = next((m for m in VCS_MARKERS if (dest / m).exists()), None)
    if found_vcs:
        REMOVED.append(False)
        return dest, [
            f"  REFUSED: {dest}",
            f"  is a version-controlled working copy ({found_vcs}/ is present).",
            "  Removing it would delete your repository history along with the",
            "  skill, including any commits you have not pushed.",
            "",
            "  Nothing was deleted. If you meant to remove it, do that with git",
            "  - or delete the directory yourself once you're sure the history",
            "  is pushed or unwanted.",
        ]

    for rel, _tmpl_rel in PER_MACHINE:
        mine = dest / rel
        name = pathlib.Path(rel).name
        if mine.is_file():
            keep = _backup_path(dest_root, rel)
            actions.append(f"  {'would preserve' if dry_run else 'preserved'} your "
                           f"{name} -> {keep}")
            if not dry_run:
                shutil.copy2(mine, keep)
        else:
            actions.append(f"  no {name} to preserve")

    actions.append(f"  {'would remove' if dry_run else 'removed'}: {dest}")
    if not dry_run:
        shutil.rmtree(dest)
    REMOVED.append(True)
    return dest, actions


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--app", choices=sorted(TARGETS), action="append",
                    help="install into a specific harness (repeatable)")
    where = ap.add_mutually_exclusive_group()
    where.add_argument("--project", metavar="DIR",
                       help="install into DIR/.claude/skills instead of a home directory")
    where.add_argument("--skills-dir", metavar="DIR",
                       help="install into DIR/<skill> instead of a home directory, "
                            "whatever DIR is: a throwaway home, a CI job, or a "
                            "harness this list does not know. Mutually exclusive "
                            "with --project, so neither can silently win")
    ap.add_argument("--list", action="store_true",
                    help="show what would happen without changing anything")
    ap.add_argument("--uninstall", action="store_true",
                    help="remove the skill; your per-machine files are preserved alongside")
    args = ap.parse_args()

    if args.skills_dir:
        root = pathlib.Path(args.skills_dir).expanduser().resolve()
        # Named after the directory it was given, so the line reads
        # "skills: .../multi-model-routing" for a home and "wfw-harness-codex: ..."
        # for a throwaway -- a destination nobody can mistake for a harness name.
        roots = {root.name or "skills-dir": root}
    elif args.project:
        roots = {"project": pathlib.Path(args.project).resolve() / ".claude" / "skills"}
    else:
        chosen = args.app or detect()
        if not chosen:
            sys.exit("No supported harness found. Looked for ~/.claude, ~/.codex "
                     "and ~/.gemini/config. Use --project DIR for a project "
                     "install.")
        roots = {n: TARGETS[n] for n in chosen}

    all_missing = []
    for name, root in roots.items():
        if args.uninstall:
            dest, actions = uninstall(root, dry_run=args.list)
        else:
            dest, actions, missing = install(root, dry_run=args.list)
            all_missing += [(name, rel) for rel in missing]
        print(f"\n{name}: {dest}")
        for a in actions:
            print(a)

    if all_missing:
        # A partial install is not success. Fail loudly and name every gap, in every target --
        # in --list too, because --list exists to catch this before a real install does it
        # silently.
        print("\nINSTALL INCOMPLETE: the source tree is missing files this skill ships:")
        for name, rel in all_missing:
            print(f"  {name}: {rel}")
        sys.exit(1)
    elif args.list:
        print("\n(--list: nothing was changed)")
    elif args.uninstall:
        if any(REMOVED):
            print("\nUninstalled. Nothing else was installed anywhere - no config "
                  "edits, no services, no registry entries.")
            print("Any MCP servers you registered are separate and stay put; remove "
                  "them with your agent's own tooling if you want them gone.")
        else:
            print("\nNothing was removed. See the reason above each target.")
    else:
        print("\nDone. The folder name must stay 'multi-model-routing' - that's "
              "what SKILL.md's name: field expects.")
        print("Start a new agent session to pick it up.")


if __name__ == "__main__":
    main()
