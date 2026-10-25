# SPDX-License-Identifier: MIT
"""Tests for install.py — install, uninstall, and the payload drift guard.

Every case here exists because of a real defect. Run:
    python3 tests/test_install.py
"""
import ast
import os
import pathlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
INSTALL = ROOT / "install.py"
SKILL = "claude-model-routing-1024"

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bash_for_tests import find_bash as _find_bash  # noqa: E402


def force_rmtree(p):
    """Remove a tree even when git has marked objects read-only (Windows).

    Clears the read-only bits up front rather than using rmtree's error hook:
    the hook is spelled `onerror` before Python 3.12 and `onexc` after, and CI
    runs 3.11 while this machine runs 3.13. Walking first works on both.
    """
    if not p.exists():
        return
    for root, dirs, files in os.walk(p):
        for name in dirs + files:
            try:
                os.chmod(os.path.join(root, name), stat.S_IWRITE)
            except OSError:
                pass
    shutil.rmtree(p, ignore_errors=True)


def run(*args, cwd=None):
    return subprocess.run([sys.executable, str(INSTALL), *args],
                          capture_output=True, text=True, timeout=180, cwd=cwd)


def git_run(*args, cwd=None, timeout=60):
    """Run git, or return None if git is not installed.

    THE one place this file spawns git. subprocess.run raises FileNotFoundError
    when the executable does not exist -- it never reaches a return code, so a
    return-code check is unreachable in that case. Three call sites were added
    without that guard, in this very file, which has had have_git() the whole
    time; on a machine without git the suite died with a CreateProcess
    traceback instead of skipping. Nothing about this skill needs git:
    install.py is pure Python and the shell scripts want curl and python3.

    A static check at the end of this file asserts nothing spawns git except
    through here, so a fourth unguarded call site cannot be added quietly.
    """
    try:
        return subprocess.run(["git", *args], cwd=cwd, capture_output=True,
                              text=True, timeout=timeout)
    except OSError:
        return None


def have_git():
    return git_run("--version") is not None


results = []
skipped = []


def _say(text):
    """print() that cannot die on a character the console codepage lacks.

    A failing check prints its detail, and the detail can be the very character the
    check exists to find (a non-cp437 literal). On a cp1252 console print() then raised
    UnicodeEncodeError and the run ended in a traceback about encoding instead of the
    name of the broken check. Unencodable characters are backslash-escaped, so the red
    line always reaches the reader. Source stays ASCII: the cp437 guard scans this file.
    """
    enc = sys.stdout.encoding or "ascii"
    print(text.encode(enc, "backslashreplace").decode(enc))


def check(name, cond, detail=""):
    results.append((name, bool(cond), detail))
    # ASCII only. The em dash that used to sit here is absent from cp437, the
    # historic cmd.exe codepage -- and it sat in the FAILURE branch, so the
    # harness raised UnicodeEncodeError on precisely the run that had bad news
    # to deliver, replacing the name of the broken check with a traceback about
    # character encoding. Same defect install.py was fixed for; it survived
    # here because the guard enforcing the rule read install.py BY NAME.
    _say(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  - {detail}" if detail and not cond else ""))


# Check names live in one place each, so a skip can never announce a name that
# no longer exists. Hardcoding them twice is the by-name habit that has cost
# this repo five times over.
VCS_UNINSTALL_CHECKS = (
    "uninstall refuses a git checkout (dir survives)",
    "uninstall refuses a git checkout (.git survives)",
    "uninstall on a checkout does not traceback",
    "uninstall on a checkout explains itself",
)
CHECKOUT_PRUNE_CHECKS = (
    "install into a checkout keeps .gitignore",
    "install into a checkout keeps .gitattributes",
    "install into a checkout keeps CHANGELOG.md",
    "install into a checkout keeps .github/workflows",
    "install into a checkout says it skipped pruning",
)


def skip(name, why):
    """Record a check that could not run, and say so.

    A skipped check must never be indistinguishable from a passing one. The
    payload drift guard silently vanished in installed copies and the suite
    still printed a clean PASS, one check shorter, with nothing to notice.
    """
    skipped.append(name)
    print(f"  SKIP {name} - {why}")


# ── 1.1 uninstall must never destroy a git checkout ──────────────────────────
# The documented Claude Code install IS the git working checkout: it has a
# SKILL.md, so the SKILL.md guard passes and rmtree takes .git with it.
# On POSIX that silently destroys unpushed history; on Windows rmtree dies on
# git's read-only objects and leaves a half-deleted tree plus a traceback.
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    run("--project", str(t))
    d = t / ".claude" / "skills" / SKILL
    if have_git():
        git_run("init", "-q", cwd=d)
        git_run("add", "-A", cwd=d)
        git_run("-c", "user.email=t@t", "-c", "user.name=t",
                "commit", "-qm", "unpushed", cwd=d)
        r = run("--project", str(t), "--uninstall")
        check(VCS_UNINSTALL_CHECKS[0], d.is_dir())
        check(VCS_UNINSTALL_CHECKS[1], (d / ".git").is_dir())
        check(VCS_UNINSTALL_CHECKS[2], "Traceback" not in (r.stdout + r.stderr))
        check(VCS_UNINSTALL_CHECKS[3],
              "git" in (r.stdout + r.stderr).lower() and r.returncode == 0,
              f"rc={r.returncode}")
        force_rmtree(d)
    else:
        for missed in VCS_UNINSTALL_CHECKS:
            skip(missed, "git is not installed, so no checkout can be built")

# ── 1.2 a preserved-notes backup must never be overwritten ───────────────────
# install -> uninstall -> install -> uninstall used to back the freshly
# templated notes over the backup holding every accumulated machine fact.
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    skills = t / ".claude" / "skills"
    d = skills / SKILL

    run("--project", str(t))
    (d / "references" / "local-notes.md").write_text(
        "REAL ACCUMULATED MACHINE FACTS\n", encoding="utf-8")
    run("--project", str(t), "--uninstall")

    run("--project", str(t))          # reinstall -> fresh template notes
    run("--project", str(t), "--uninstall")

    backups = sorted(p for p in skills.glob(f"{SKILL}.local-notes*.md"))
    check("two uninstall cycles leave two backups", len(backups) >= 2,
          f"found {len(backups)}: {[b.name for b in backups]}")
    kept = any("REAL ACCUMULATED" in b.read_text(encoding="utf-8", errors="replace")
               for b in backups)
    check("the real accumulated notes survive a second cycle", kept)

# ── 1.2b the exclude list is per-machine too, and gets the same protection ───
# Same three failures as local-notes.md, one file over: an install that did not
# create it would leave the local tier offering this machine's private ids; one
# that overwrote it would delete the exclusion somebody wrote after an incident;
# one that pruned or deleted it on uninstall would do the same thing more
# quietly. The template must also stay inert -- an active pattern in it would
# exclude that id on EVERY machine that installs the skill.
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    skills = t / ".claude" / "skills"
    d = skills / SKILL
    excl = d / "references" / "local-excludes"

    run("--project", str(t))
    check("install creates this machine's local-excludes from the template",
          excl.is_file(), str(excl))
    check("...and the created copy excludes nothing until you edit it -- every"
          " line is still a comment",
          excl.is_file() and not [ln for ln in excl.read_text(encoding="utf-8").splitlines()
                                  if ln.strip() and not ln.strip().startswith("#")])

    excl.write_text("# my machine\nhalo/*\n", encoding="utf-8")
    run("--project", str(t))                       # reinstall over the top
    # Guarded rather than a bare read: on the red run the file does not exist,
    # and a traceback here would end the suite instead of reporting the checks
    # that follow -- the defect the em-dash in this file's own failure branch
    # already caused once.
    check("reinstalling never overwrites the exclude list you edited",
          excl.is_file() and "halo/*" in excl.read_text(encoding="utf-8"))
    check("...and pruning keeps it, like local-notes.md",
          excl.is_file())

    run("--project", str(t), "--uninstall")
    backups = sorted(p for p in skills.glob(f"{SKILL}.local-excludes*"))
    check("uninstall preserves your exclude list beside the install",
          any("halo/*" in b.read_text(encoding="utf-8", errors="replace")
              for b in backups), f"found {[b.name for b in backups]}")

    run("--project", str(t))
    excl.write_text("# my machine\nother-harness-*\n", encoding="utf-8")
    run("--project", str(t), "--uninstall")
    backups = sorted(p for p in skills.glob(f"{SKILL}.local-excludes*"))
    check("a second cycle adds a backup instead of overwriting the first",
          len(backups) >= 2 and any("halo/*" in b.read_text(encoding="utf-8", errors="replace")
                                    for b in backups),
          f"found {[b.name for b in backups]}")

# ── 1.3 an installed copy must be able to uninstall itself ───────────────────
# install.py was absent from PAYLOAD, so an install had no uninstaller in it.
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    run("--project", str(t))
    d = t / ".claude" / "skills" / SKILL
    check("install.py ships with the install", (d / "install.py").is_file())
    if (d / "install.py").is_file():
        # run the INSTALLED copy, with no clone anywhere in sight
        r = subprocess.run([sys.executable, str(d / "install.py"),
                            "--project", str(t), "--uninstall"],
                           capture_output=True, text=True, timeout=180)
        check("an installed copy can uninstall itself", not d.exists(),
              (r.stdout + r.stderr)[-200:])

# ── install must never prune inside a VCS working copy ───────────────────────
# The documented Claude Code install IS the git checkout. Pruning there deleted
# every tracked file not in PAYLOAD -- .gitignore, .gitattributes,
# .github/workflows/, docs/index.html, CHANGELOG -- because the VCS skip only
# covered paths INSIDE .git/. Pruning exists to clean stale files out of a
# copied install; in a checkout git already does that job.
if have_git():
    with tempfile.TemporaryDirectory() as td:
        t = pathlib.Path(td)
        run("--project", str(t))
        d = t / ".claude" / "skills" / SKILL
        git_run("init", "-q", cwd=d)
        # files a real checkout has that PAYLOAD does not list
        (d / ".gitignore").write_text("references/local-notes.md\n", encoding="utf-8")
        (d / ".gitattributes").write_text("* text=auto eol=lf\n", encoding="utf-8")
        (d / "CHANGELOG.md").write_text("# Changelog\n", encoding="utf-8")
        (d / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
        (d / ".github" / "workflows" / "test.yml").write_text("name: test\n", encoding="utf-8")

        r = run("--project", str(t))          # reinstall over the checkout

        check(CHECKOUT_PRUNE_CHECKS[0], (d / ".gitignore").is_file())
        check(CHECKOUT_PRUNE_CHECKS[1], (d / ".gitattributes").is_file())
        check(CHECKOUT_PRUNE_CHECKS[2], (d / "CHANGELOG.md").is_file())
        check(CHECKOUT_PRUNE_CHECKS[3],
              (d / ".github" / "workflows" / "test.yml").is_file())
        check(CHECKOUT_PRUNE_CHECKS[4],
              "prun" in (r.stdout + r.stderr).lower())
        force_rmtree(d)
else:
    # This block had no else at all: five checks vanished with nothing printed,
    # so a git-less run reported a clean PASS eleven checks short.
    for missed in CHECKOUT_PRUNE_CHECKS:
        skip(missed, "git is not installed, so no checkout can be built")

# ── every shipped script must be valid bash, checked before it is run ────────
# codex_models.sh shipped three separate syntax errors during development, all
# the same root cause: a bash `python3 -c '...'` block has no escape for an
# embedded single quote, and one turned up not just in code (an f-string, then
# a "fixed" version that used single-quoted Python strings instead) but in a
# COMMENT ("CI's 3.11" -- an apostrophe). Re-reading the file by eye missed it
# three times in a row. `bash -n` is a syntax-only check, no execution, and it
# catches this class immediately and mechanically -- proven by feeding it a
# deliberately reintroduced copy of the exact bug and watching it fail with
# the identical "unexpected token" this file's problems actually produced.
def find_bash():
    """Same resolution as test_call_local.py and test_benchmarks.py: on
    Windows `bash` may be the WSL launcher, which cannot resolve C:/ paths.

    The candidate is probed against scripts/ before it is returned -- being on
    PATH is not evidence that it can read a C:/ path, and a launcher that
    cannot reported it as "No such file or directory" for a script that was
    sitting right there. None here, rather than an exit, because this suite has
    one check that needs bash and 33 that do not.
    """
    return _find_bash("every shipped script must be syntactically valid bash",
                      probe=ROOT / "scripts")


bash_bin = find_bash()
if bash_bin is None:
    skip("every shipped script is syntactically valid bash",
         "no POSIX bash found that can read this tree")
else:
    # git ls-files ALONE only sees tracked files. That is precisely what let
    # this guard ship blind to codex_models.sh itself -- brand new, untracked
    # at the moment this check was written, so `git ls-files scripts/*.sh`
    # silently returned only the two already-committed scripts and this check
    # passed having verified nothing. Union with --others --exclude-standard,
    # the same fix the payload drift guard above already needed for the exact
    # same reason.
    # Inlined rather than calling the git_files() helper below: that helper
    # is defined later in this file (the payload-drift section), and calling
    # it here would be the exact ordering bug already hit once today
    # (skill_md used before its own assignment). Same correctness rule as
    # git_files(): a completed git_run() with returncode != 0 -- e.g. run
    # outside any repository at all, which is exactly a real installed copy
    # with no .git anywhere -- is NOT success with empty output. Checking
    # only `is not None` let that case through as "0 scripts found" rather
    # than "unknown, fall back to the glob": found by running this guard
    # from an actual install, not from the checkout, the same category of
    # miss that shipped the docs/index.html crash two commits ago.
    tracked_r = git_run("ls-files", "scripts/*.sh", cwd=ROOT)
    untracked_r = git_run("ls-files", "--others", "--exclude-standard",
                          "scripts/*.sh", cwd=ROOT)
    tracked_ok = tracked_r is not None and tracked_r.returncode == 0
    untracked_ok = untracked_r is not None and untracked_r.returncode == 0
    if tracked_ok and untracked_ok:
        scripts_to_check = sorted(set(tracked_r.stdout.split())
                                  | set(untracked_r.stdout.split()))
    else:
        scripts_to_check = sorted(p.relative_to(ROOT).as_posix()
                                  for p in (ROOT / "scripts").glob("*.sh"))
    bad_syntax = []
    for rel in scripts_to_check:
        r = subprocess.run([bash_bin, "-n", str(ROOT / rel)],
                           capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            bad_syntax.append(f"{rel}: {r.stderr.strip().splitlines()[-1] if r.stderr.strip() else 'syntax error'}")
    check(f"every shipped script ({len(scripts_to_check)}) is syntactically valid bash",
          scripts_to_check and not bad_syntax, "; ".join(bad_syntax))

# ── printed output must survive a legacy console codepage ────────────────────
# cp437 is the historic cmd.exe default and has no em dash. An em dash in a
# print() raised UnicodeEncodeError mid-install, after files had been copied,
# leaving a partial install. cp1252 hides it: that codepage HAS the character.
#
# SCOPE, deliberately: the rule is "printed strings are ASCII", NOT "files are
# ASCII". Comments never reach a stream, so they are exempt and are skipped
# below. Non-ASCII characters remain in comments across install.py and
# call_local.sh and that is fine. Do not "finish the job" on them - it hardens
# nothing, and widening this check would make it fail for a reason that cannot
# hurt anyone.
#
# EVERY shipped .py, never one by name. Reading only install.py was the bug:
# the test harness itself printed em dashes in its own failure branch for two
# releases, so a real failure on cmd.exe surfaced as UnicodeEncodeError instead
# of the name of the broken check. Fourth outing for the by-name habit, after
# the exec-bit guard, shellcheck and NOT_SHIPPED. Enumerate from the repo, and
# fall back to PAYLOAD so an installed copy still checks what it shipped.
# One declared root for BOTH repo-wide guards below (cp437 literals, payload drift): install.py's
# REPO_SUBTREE. git is always asked with cwd=ROOT, so it lists only that subtree.
sys.path.insert(0, str(ROOT))
import install as installer  # noqa: E402


def why_not_the_repo():
    """None when ROOT is this repo's own checkout, else the reason it isn't.

    Two separate failure modes, and only checking for the first left the
    second failing loudly:

    1. NO git. `git ls-files` outside a repository exits 128 with EMPTY
       stdout. Ignoring the return code turned "git cannot answer" into
       "nothing is unaccounted for", so the guard printed ok in every
       installed copy -- exactly where tests/ ships, for users to verify their
       own install.
    2. The WRONG git. Installed under a user's own project (`--project`, which
       install.py documents), git succeeds and enumerates THEIR repo. The
       guard then failed, naming `references/local-notes.md` -- the file the
       installer had just created for them on purpose -- as unaccounted for.
       A false alarm on the verification path is worse than a silent pass.

    So test identity, not availability. This is repo-development machinery; it
    runs only in the repo.
    """
    r = git_run("rev-parse", "--show-toplevel", cwd=ROOT)
    if r is None:
        return "git is not installed, so it cannot enumerate the repo"
    if r.returncode != 0:
        return "not a git checkout, so git cannot enumerate the repo"
    top = pathlib.Path(r.stdout.strip()).resolve()
    # The declared subtree, not the toplevel: install.py says where this skill lives inside
    # its repository (REPO_SUBTREE), so a merged repo can own just its own directory while an
    # install under someone else's project still reads as a different repository.
    owned = (top / installer.REPO_SUBTREE).resolve()
    if owned != ROOT.resolve():
        return (f"this is an install inside a different repository ({top}), or REPO_SUBTREE="
                f"{installer.REPO_SUBTREE!r} does not name where this skill lives in it")
    return None


def git_files(*args):
    r = git_run("ls-files", *args, cwd=ROOT)
    return r.stdout.split() if r is not None and r.returncode == 0 else None

scope_reason = why_not_the_repo()
py_files = git_run("ls-files", "*.py", cwd=ROOT) if scope_reason is None else None
if py_files is not None and py_files.returncode == 0 and py_files.stdout.split():
    scan = py_files.stdout.split()
else:
    # No git - an installed copy. Walk the tree instead; still enumerated,
    # never a hand-kept list of names.
    scan = sorted(p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*.py")
                  if "__pycache__" not in p.parts)
# Every non-docstring string literal, found by parsing -- NOT a hand-kept list
# of call patterns. The previous version scanned lines containing one of
# ("print(", "actions.append(", "sys.exit(", "return dest, ["), which is the
# by-name habit wearing different clothes: sys.stderr.write(), sys.stdout
# .write(), raise SystemExit() and logging.*() all evaded it (measured). The
# file scope was widened to every shipped .py without anyone asking whether the
# PATTERN scope was right, and no later change touched the line.
#
# Docstrings are the deliberate exemption: they are documentation and never
# reach a stream. Comments are invisible to the parser, so they are excluded
# for free rather than by a startswith("#") that a trailing comment defeats.
# Verified to produce no false positives across all four shipped .py files.
def offending_literals(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                docs.add(id(first.value))
    out = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        if id(node) in docs:
            continue
        try:
            node.value.encode("cp437")
        except UnicodeEncodeError as e:
            out.append((node.lineno, e.object[e.start:e.end]))
    return out


bad = []
for rel in scan:
    f = ROOT / rel
    if not f.is_file():
        continue
    bad += [f"{rel}:{n} {ch!r}" for n, ch in offending_literals(f)]
check(f"string literals are cp437-safe across all {len(scan)} shipped .py files",
      not bad, "; ".join(bad[:4]))

# ── payload drift guard ──────────────────────────────────────────────────────
# PAYLOAD is hand-maintained, so a new reference doc could silently fail to
# ship. That is the same drift that left the 0.3.0 and 0.3.1 docs behind the
# work, one layer down. Every tracked file must be shipped or explicitly
# excluded — "forgotten" is no longer a state this repo can be in.
SHIPPED = set(installer.PAYLOAD)

# A per-machine file must never be shipped, and its template must be. The drift
# guard below covers the template (a tracked file that is neither shipped nor
# excluded); this names the other half, because a .gitignore edit that
# un-ignored local-excludes would ship one machine's model names with no other
# check noticing.
# Both read from install.py's own lists rather than repeating the paths here --
# and they sit AFTER the import, because this file has already been bitten once
# by using a name before its own assignment.
check("the per-machine exclude list is not in PAYLOAD",
      "references/local-excludes" not in SHIPPED)
check("...and its template is, so an install can create it",
      "references/local-excludes.example" in SHIPPED)
# getattr, not a direct attribute read: on the red run this name does not
# exist, and an AttributeError would end the suite here -- losing the drift
# guard below, which is the one check that would name the real problem. The
# `bool(per_machine) and` is what stops the emptiness from passing vacuously.
per_machine = getattr(installer, "PER_MACHINE", None)
check("install.py declares its per-machine files in one place, so creating,"
      " pruning and preserving them cannot drift apart",
      isinstance(per_machine, list) and len(per_machine) >= 2
      and all(isinstance(e, tuple) and len(e) == 2 for e in per_machine),
      f"{per_machine!r}")
check("...and every one of them has a template in PAYLOAD, or install cannot"
      " create it",
      bool(per_machine) and all(t in SHIPPED for _, t in per_machine),
      f"{[t for _, t in (per_machine or []) if t not in SHIPPED]}")

# No extension filter: the guard's set must be the SAME set prune operates on,
# or the two drift apart and the guard stops meaning anything. Every tracked
# file is named in one list or the other -- .gitignore, .gitattributes,
# docs/index.html, docs/.nojekyll and the workflow included.
# Named once. The skip loop used to repeat these as literals, so renaming a
# check left the skip announcing a name that existed nowhere -- the by-name
# habit again, introduced in the very commit that deleted a hardcoded count for
# being this exact class.
DRIFT_CHECKS = (
    "every tracked file is shipped or explicitly excluded",
    "a second file in docs/audits/ does not break the guard",
)

not_the_repo = scope_reason
tracked = git_files() if not not_the_repo else None
# Untracked-but-not-ignored files count too. git ls-files sees only what is
# already staged or committed, so a brand-new reference doc stayed invisible to
# this guard until someone ran `git add` -- CI caught it, but only a step later
# than the author needed. --others --exclude-standard closes that gap while
# still respecting .gitignore, so local-notes.md and __pycache__ stay exempt.
untracked = git_files("--others", "--exclude-standard") if not not_the_repo else None

if tracked is None or untracked is None:
    # Name every check that did not run, one skip() each. The label used to
    # carry a hardcoded "(3 checks)" when only 2 were lost -- a literal count
    # is the same fossil class as a dated filename or a sed line range, and it
    # put a false number inside the machinery added for honesty. Counting
    # itself cannot drift.
    for missed in DRIFT_CHECKS:
        skip(missed, not_the_repo or "git could not enumerate the repo")
else:
    # Use install.py's own matcher, so the guard and the exclusion list
    # cannot drift apart about what "excluded" means.
    unaccounted = sorted(f for f in (set(tracked) | set(untracked))
                         if f not in SHIPPED and not installer.is_excluded(f))
    check(DRIFT_CHECKS[0], not unaccounted,
          f"add to PAYLOAD or NOT_SHIPPED: {unaccounted}")

    # Prove the directory form actually holds when a second file lands there --
    # the failure mode a literal filename entry would have had.
    audits = ROOT / "docs" / "audits"
    if audits.is_dir():
        probe = audits / "audit-lite-probe-9999-12-31.md"
        probe.write_text("probe\n", encoding="utf-8")
        try:
            loose = git_files("--others", "--exclude-standard") or []
            leftover = [f for f in loose
                        if f not in SHIPPED and not installer.is_excluded(f)]
            check(DRIFT_CHECKS[1], not leftover, f"{leftover}")
        finally:
            probe.unlink()
    else:
        skip(DRIFT_CHECKS[1], "docs/audits/ is not present here")

overlap = sorted(f for f in SHIPPED if installer.is_excluded(f))
check("no file is both shipped and excluded", not overlap, f"{overlap}")

# Exclusions must be patterns, not names. A literal filename means the next
# file added beside it fails this guard and forces an unrelated edit -- the
# by-name habit that has already cost this repo four times.
literal_files = [e for e in installer.NOT_SHIPPED
                 if not e.endswith("/") and "/" in e and e.count("/") >= 2]
check("no exclusion names a file inside a nested directory", not literal_files,
      f"prefer a trailing-slash directory entry: {literal_files}")

# Depth was the wrong property to test. It caught the dated audit report only
# because that report happened to sit two directories down; the identical
# fossil at docs/ or the repo root sailed through (measured). What actually
# makes an entry a fossil is the date in it, at any depth. CHANGELOG.md and
# .gitignore are legitimate literal names, which is why this tests for the
# date rather than banning literals outright.
dated = [e for e in installer.NOT_SHIPPED if re.search(r"\d{4}-\d{2}-\d{2}", e)]
check("no exclusion entry carries a date", not dated,
      f"exclude the directory instead: {dated}")

missing = sorted(rel for rel in installer.PAYLOAD if not (ROOT / rel).is_file())
check("every PAYLOAD entry exists in the repo", not missing, f"{missing}")

# ── a destination that is not a harness at all: --skills-dir ─────────────────
# TARGETS is one fixed ~ path, so without this there is no way
# to install into a throwaway home, a CI job, or a harness TARGETS has never heard
# of -- which is what the wrapper at the repo root needs in order to put both
# layers into one harness, and what a proof that a harness reads a directory needs
# before it can be run anywhere but on the author's machine. --skills-dir DIR puts
# the skill at DIR/<name> and nothing else in DIR. Mutually exclusive with
# --project, so passing both cannot end with one of them silently winning.
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    throwaway = t / "my-throwaway-skills"
    r = run("--skills-dir", str(throwaway))
    landed = throwaway / SKILL / "SKILL.md"
    check("--skills-dir installs into DIR/<skill>, not DIR/.claude/skills",
          r.returncode == 0 and landed.is_file() and not (throwaway / ".claude").exists(),
          f"exit {r.returncode}; "
          f"tree={sorted(p.name for p in throwaway.iterdir()) if throwaway.is_dir() else 'absent'}")
    r = run("--skills-dir", str(t), "--project", str(t))
    # Exit 2 alone is not the property: argparse also exits 2 for an unknown
    # argument, so this would pass on an installer that had no --skills-dir at
    # all. It is the CONFLICT that has to be named.
    check("--skills-dir and --project together are refused, not silently resolved",
          r.returncode == 2
          and "not allowed with" in (r.stdout + r.stderr),
          f"exit {r.returncode}: "
          + ((r.stdout + r.stderr).strip().splitlines() or [""])[-1])

# ── every target follows the home the harness itself resolves ────────────────
# "Claude Code reads ~/.claude/skills" is only checkable against the machine's own
# home resolution, so this runs the installer in a subprocess with a relocated
# home: whatever it writes under a fake USERPROFILE is what it would write under
# the real one. Note what it therefore CANNOT do -- touch the real ~/.claude -- which is why this suite is safe to run. Measured: Path.home() is USERPROFILE on Windows and $HOME
# elsewhere, so both are set.
#
# One app per subprocess, so a failure names the target it is about instead of
# "the command that named four of them".
def relocated(app, env_extra):
    """Install one app with the homes below relocated; report where it landed."""
    proc = subprocess.run([sys.executable, str(INSTALL), "--app", app],
                          capture_output=True, text=True, timeout=180,
                          env=dict(os.environ, **env_extra))
    return (proc.returncode, proc.stdout + proc.stderr)


with tempfile.TemporaryDirectory() as td:
    fake_home = pathlib.Path(td) / "home"
    dsh_home = pathlib.Path(td) / "dsh-stock"
    fake_env = {"USERPROFILE": str(fake_home), "HOME": str(fake_home)}
    rc, out = relocated("claude", fake_env)
    claude_md = fake_home / ".claude" / "skills" / SKILL / "SKILL.md"
    check("--app claude follows a relocated home (USERPROFILE)",
          rc == 0 and claude_md.is_file(),
          f"exit {rc}; found={sorted(p.as_posix() for p in fake_home.rglob('SKILL.md'))} {out.strip()[-160:]}")
    old = fake_home / ".claude" / "skills" / "multi-model-routing"
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("old", encoding="utf-8")
    rc, out = relocated("claude", fake_env)
    check("an old multi-model-routing folder is noted, never deleted",
          rc == 0 and (old / "SKILL.md").is_file() and "remove the old folder by hand" in out,
          f"exit {rc}; {out.strip()[-200:]}")
    check("targets are Claude Code only",
          sorted(installer.TARGETS) == ["claude"] and "agents/openai.yaml" not in installer.PAYLOAD,
          f"{sorted(installer.TARGETS)}")

# ── install() must prune files left by an older version ──────────────────────
with tempfile.TemporaryDirectory() as td:
    t = pathlib.Path(td)
    run("--project", str(t))
    d = t / ".claude" / "skills" / SKILL
    stale = d / "references" / "renamed-away.md"
    stale.write_text("left over from an older version\n", encoding="utf-8")
    notes = d / "references" / "local-notes.md"
    notes.write_text("MY MACHINE FACTS\n", encoding="utf-8")
    run("--project", str(t))                      # reinstall over the top
    check("reinstalling prunes a stale file", not stale.exists())
    check("pruning never removes local-notes.md", notes.is_file())
    check("pruning preserves local-notes.md content",
          notes.is_file() and "MY MACHINE FACTS" in notes.read_text(encoding="utf-8"))

# ── a PAYLOAD entry missing from the source tree must fail the install ───────
# Not hypothetical: a merge candidate that held scripts/call_local.sh back printed
# "MISSING in source, skipped: scripts/call_local.sh", then "Done.", and exited 0.
# An install missing the skill's main script -- named 5 times in its own SKILL.md --
# is not a partial success. Runs a COPY of this repo with one PAYLOAD file deleted,
# so ROOT itself, which the guard above just proved is complete, is never touched.
#
# EVERY entry, not just the .sh one. This block used to delete scripts/call_local.sh
# and nothing else, which asserted a general property -- a missing PAYLOAD entry is a
# broken install -- by testing one instance of it. The audit that measured it (the
# handoff's section 3.2) narrowed install.py's `missing.append` back to `.sh` files,
# kept the suite fully green, and reproduced the original defect verbatim by deleting
# references/local-backends.md: "MISSING in source, skipped", then "Done.", exit 0.
# 15 of that release's 18 PAYLOAD entries were unprotected by the test as written.
# The loop below is driven by install.py's own PAYLOAD, so an entry added tomorrow is
# covered tomorrow and no entry can be the only one that is checked.
#
# The one entry that cannot be deleted from the tree under test is install.py: remove
# the installer and there is no program left to run. That entry runs from a launcher
# that execs the shipped installer's own source with __file__ pointing at the gutted
# tree -- which is the single thing install.py reads to decide what its source is
# (SRC = Path(__file__).resolve().parent). Every other entry goes through the real
# file in the real tree, exactly as a user would run it.
GUTTED_INSTALLER = (
    "import sys, pathlib\n"
    "src = pathlib.Path(sys.argv[1]).read_text(encoding='utf-8')\n"
    "here = sys.argv[2]\n"
    "sys.argv = [here] + sys.argv[3:]\n"
    "exec(compile(src, here, 'exec'), {'__name__': '__main__', '__file__': here})\n"
)


def broken_install_command(broken_src, *args):
    """How to run the installer that lives in a gutted source tree."""
    broken_install = broken_src / "install.py"
    if broken_install.is_file():
        return [sys.executable, str(broken_install), *args]
    return [sys.executable, "-c", GUTTED_INSTALLER, str(ROOT / "install.py"),
            str(broken_install), *args]


def missed_why(rc, out, rel, extra=""):
    """The rule each gutted tree must satisfy, as a list of what it broke."""
    bad = []
    if rc == 0:
        bad.append(f"exit {rc}, so it claimed success")
    if f"MISSING in source, skipped: {rel}" not in out:
        bad.append(f"it never named {rel} as missing in source")
    if "Done." in out:
        bad.append("a failed install printed Done.")
    if extra:
        bad.append(extra)
    return "; ".join(bad)


with tempfile.TemporaryDirectory() as td:
    for rel in installer.PAYLOAD:
        src = pathlib.Path(td) / ("src-" + rel.replace("/", "_").replace(".", "_"))
        shutil.copytree(ROOT, src, ignore=shutil.ignore_patterns("__pycache__", ".git"))
        (src / rel).unlink()

        target = pathlib.Path(td) / (src.name + "-target")
        r = subprocess.run(broken_install_command(src, "--project", str(target)),
                           capture_output=True, text=True, timeout=180)
        why = missed_why(r.returncode, r.stdout, rel)
        check(f"{rel}: a missing PAYLOAD entry fails the install",
              not why, why or f"exit {r.returncode}")

        # --list must refuse the same way: it exists to catch exactly this before a
        # real install does, and it shares install()'s `missing` with the real path,
        # so it is the same claim one flag over and gets the same per-entry loop.
        # Its target is a path nothing has written yet -- the real run above legitimately
        # leaves a partial copy behind before it reports the gap, so reusing that path
        # would fail this check for the real run's reason instead of --list's.
        target2 = pathlib.Path(td) / (src.name + "-list-target")
        r2 = subprocess.run(broken_install_command(src, "--project", str(target2), "--list"),
                            capture_output=True, text=True, timeout=180)
        why2 = missed_why(r2.returncode, r2.stdout, rel,
                          "" if not target2.exists() else
                          f"--list created {target2}; a dry run must change nothing")
        check(f"{rel}: --list refuses the same way and changes nothing",
              not why2, why2 or f"exit {r2.returncode}")
        shutil.rmtree(src, ignore_errors=True)

# ── SKILL.md's frontmatter must respect claude.ai's own upload limits ────────
# Not hypothetical: the description grew past 1024 chars when OpenCode Zen was
# added to the trigger list, and the first anyone learned of it was claude.ai's
# own upload dialog rejecting the file -- "field 'description' in SKILL.md must
# be at most 1024 characters". Nothing in 72 prior checks validated the one
# field a human never reads but the platform enforces on every upload.
def folded_field(fm_text, key):
    """A `key: >-` YAML folded block scalar's resolved string.

    Deliberately not a general YAML parser and no PyYAML import -- every check
    in this suite runs on bare stdlib so it cannot break on a machine that
    installs skills but never pips anything. This file has exactly one shape
    to handle: `key: >-` then 2-space-indented lines until the next top-level
    key or the closing `---`.
    """
    m = re.search(rf"^{key}:\s*>-\s*\n((?:  .+\n?)+)", fm_text, re.M)
    return " ".join(l.strip() for l in m.group(1).splitlines() if l.strip()) \
        if m else None


skill_md_src = (ROOT / "SKILL.md").read_text(encoding="utf-8")
frontmatter = skill_md_src.split("---", 2)[1]
skill_description = folded_field(frontmatter, "description")
check("SKILL.md's description field exists and is a folded block scalar",
      skill_description is not None)
if skill_description is not None:
    check("SKILL.md's description is within claude.ai's 1024-char upload limit",
          len(skill_description) <= 1024,
          f"{len(skill_description)} chars, {len(skill_description) - 1024} over")

# ── every backend SKILL.md lists must appear on the human surfaces ───────────
# Doc drift has been the single most repeated defect in this repo. The backend
# roster is the thing most likely to drift next: it lives in SKILL.md's
# numbered list, README.md's opening paragraph and MANUAL.md's cost table, and
# adding a backend means touching all three. Read the roster from SKILL.md
# rather than hand-keeping a list here, so a seventh backend is covered the
# moment it lands.
#
# docs/index.html IS included. It was exempted once as "a marketing surface,
# not a reference" -- and it went stale within a single tag: the published
# landing page still showed a four-tier ladder with no OpenCode Zen, and still
# carried the privacy line that was rewritten for being untrue. An exemption is
# a promise that a surface does not matter; this one was wrong within hours.
roster_block = skill_md_src.split("model backends", 1)[-1].split("## ", 1)[0]
backends = re.findall(r"^\d+\.\s+\*\*(.+?)\*\*", roster_block, re.M)
# Normalise to the distinctive product name: SKILL.md says "Codex CLI" where a
# table cell reasonably says "Codex". Matching the raw roster string would fail
# for a naming choice rather than for real drift.
KEYS = {}
for b in backends:
    key = b.split(" (")[0].strip()
    for suffix in (" CLI", " subagents"):
        if key.endswith(suffix):
            key = key[: -len(suffix)]
    KEYS[b] = key
SURFACES = ("README.md", "docs/MANUAL.md", "docs/index.html")
# README.md and docs/MANUAL.md are in PAYLOAD, so every install has them.
# docs/index.html is deliberately NOT -- it is excluded in NOT_SHIPPED,
# published only via Pages. Reading it unconditionally crashes this test in
# every installed copy: proven by running the shipped suite from a real
# install, not just from the checkout, which is the one thing that would have
# caught it before it shipped. Missing-in-a-real-install is expected and is
# not drift; only check a surface that is actually present here.
missing = []
checked = []
for surface in SURFACES:
    path = ROOT / surface
    if not path.is_file():
        continue
    checked.append(surface)
    text = path.read_text(encoding="utf-8")
    for full, key in KEYS.items():
        if key == "Claude":
            continue          # appears everywhere; carries no drift signal
        if key not in text:
            missing.append(f"{surface} is missing {key!r}")
check(f"every backend in SKILL.md's roster ({len(KEYS)}) is named on all "
      f"{len(checked)} present human surfaces", backends and checked and not missing,
      f"roster={sorted(KEYS.values())} checked={checked} {missing}")

# ── nothing may spawn git except through git_run() ───────────────────────────
# The instance was three unguarded call sites that killed the suite on a
# machine without git. The CLASS is "a guard exists in this file and the next
# call site doesn't use it" -- which is how all three got written, twice while
# fixing git-related findings. Read this file's own source rather than trusting
# anyone to remember: a fourth raw call cannot land quietly.
# An AST walk, not a text scan: a substring search answers "does this string
# appear", which is not the question. The question is whether a call to
# subprocess.run(["git", ...]) exists outside git_run's body, and only the
# parse tree knows where a body ends.
tree = ast.parse(pathlib.Path(__file__).read_text(encoding="utf-8"))
guard = next((n for n in ast.walk(tree)
              if isinstance(n, ast.FunctionDef) and n.name == "git_run"), None)
inside = set(range(guard.lineno, guard.end_lineno + 1)) if guard else set()
unguarded = []
for node in ast.walk(tree):
    if not isinstance(node, ast.Call):
        continue
    fn = node.func
    # ANY subprocess entry point, not `run` alone. Matching only `run` made
    # this guard narrower than its own name: subprocess.check_output(["git",
    # ...]) and Popen(["git", ...]) both sailed through, and check_output is
    # the natural choice for exactly the read-only queries this file makes --
    # so the most likely next call site was the one that evaded the check, and
    # it raises FileNotFoundError identically. The property is "spawns git",
    # not "calls subprocess.run".
    if not (isinstance(fn, ast.Attribute)
            and isinstance(fn.value, ast.Name) and fn.value.id == "subprocess"):
        continue
    if not node.args or not isinstance(node.args[0], ast.List) or not node.args[0].elts:
        continue
    head = node.args[0].elts[0]
    if (isinstance(head, ast.Constant) and head.value == "git"
            and node.lineno not in inside):
        unguarded.append(f"line {node.lineno} (subprocess.{fn.attr})")
check("git is spawned only through git_run(), which survives git being absent",
      guard is not None and not unguarded,
      f"guard_found={guard is not None} unguarded={unguarded}")

# A skip announced with a bare print() is invisible to the tally, which is how
# "SKIP git-checkout case (no git)" hid four checks while a fifth block hid
# five more with no message at all. Skips go through skip() or they do not
# count -- enforced from the parse tree, not from anyone remembering.
loose_skips = []
for node in ast.walk(tree):
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "print" and node.args):
        continue
    arg = node.args[0]
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) \
            and arg.value.strip().startswith("SKIP"):
        loose_skips.append(f"line {node.lineno}")
check("every skip goes through skip(), never a bare print", not loose_skips,
      f"unrecorded: {loose_skips}")

print()
bad = [n for n, ok, _ in results if not ok]
# Skips are reported in the tally, never swallowed. This suite used to print a
# clean "PASS: 21" in an installed copy and "PASS: 22" in the repo, with
# nothing to say which check had gone missing or why.
tail = f" ({len(skipped)} skipped: {'; '.join(skipped)})" if skipped else ""
if bad:
    print(f"FAIL: {len(bad)}/{len(results)} - {'; '.join(bad)}{tail}")
    sys.exit(1)
print(f"PASS: {len(results)} install.py checks{tail}")
