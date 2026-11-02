# SPDX-License-Identifier: MIT
"""Tests for scripts/benchmarks.sh.

Runs entirely against a FIXTURE cache via BENCHMARKS_CACHE, so it needs no
network and never touches the real cache or epoch.ai. Every case here exists
because the 2026-08-09 audit found a defect on an untested path.

Run: python3 tests/test_benchmarks.py
"""
import os
import re
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bash_for_tests import bash_or_skip  # noqa: E402  (path set just above)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPT = (ROOT / "scripts" / "benchmarks.sh").as_posix()


def find_bash():
    """Same resolution as test_call_local.py, shared in bash_for_tests.py: on
    Windows `bash` may be the WSL launcher, which cannot resolve C:/ paths, and
    the candidate is probed with a real path before it is used."""
    return bash_or_skip("benchmarks.sh needs a POSIX bash", SCRIPT)


BASH = find_bash()

# A file WITH accessibility (like the real capabilities index) and one WITHOUT
# (like the real swe_bench_verified) -- that asymmetry is what FINDING-003 was.
CAPABILITIES = """Model version,ECI Score,Model accessibility,Organization
open-big_high,160.0,Open weights (unrestricted),TestOrg
open-big_low,160.0,Open weights (unrestricted),TestOrg
closed-top,161.0,API access,TestOrg
open-small,140.0,Open weights (non-commercial),TestOrg
closed-mid,150.0,API access,TestOrg
no-score,,API access,TestOrg
"""

CODING = """Model version,mean_score,Organization
closed-top,0.83,TestOrg
open-big,0.79,TestOrg
"""


# Effort variants, spelled as the real capabilities index spells them.
EFFORT_ROWS = """Model version,ECI Score,Model accessibility,Organization
alpha,145.0,API access,TestOrg
alpha_high,150.0,API access,TestOrg
alpha_low,140.0,API access,TestOrg
open_llama_7b,100.0,Open weights (unrestricted),TestOrg
allefforts_high,83.0,API access,TestOrg
allefforts_low,84.0,API access,TestOrg
allefforts_medium,86.0,API access,TestOrg
allefforts_minimal,90.0,API access,TestOrg
allefforts_none,89.0,API access,TestOrg
allefforts_xhigh,88.0,API access,TestOrg
allefforts_max,87.0,API access,TestOrg
allefforts_unknown,85.0,API access,TestOrg
"""


def make_cache(capabilities=CAPABILITIES):
    d = pathlib.Path(tempfile.mkdtemp())
    (d / "epoch_capabilities_index.csv").write_text(capabilities, encoding="utf-8")
    (d / "swe_bench_verified.csv").write_text(CODING, encoding="utf-8")
    (d / ".fetched").write_text("fixture\n", encoding="utf-8")   # fresh -> no refetch
    return d


def table_rows(out):
    """The data rows under the table's dashed rule, each split into fields."""
    lines = out.splitlines()
    rule = next((i for i, ln in enumerate(lines)
                 if ln.strip() and set(ln.strip()) == {"-"}), None)
    if rule is None:
        return []
    rows = []
    for ln in lines[rule + 1:]:
        if not ln.strip():
            break
        rows.append(ln.split())
    return rows


def run(*args, cache=None, timeout=120):
    env = {**os.environ, "BENCHMARKS_CACHE": str(cache)}
    return subprocess.run([BASH, SCRIPT, *args], capture_output=True, text=True,
                          timeout=timeout, env=env)


results = []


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
    results.append((name, bool(cond)))
    # ASCII only -- an em dash here is absent from cp437 (the historic cmd.exe
    # codepage) and sat in the FAILURE branch, so the harness raised
    # UnicodeEncodeError on exactly the run that had something to report.
    _say(f"  {'ok  ' if cond else 'FAIL'} {name}" + (f"  - {detail}" if detail and not cond else ""))


CACHE = make_cache()

# --- it reads the cache and ranks correctly, without hitting the network -----
r = run("--limit", "3", cache=CACHE)
check("ranks from the cache without a refetch", r.returncode == 0 and "closed-top" in r.stdout,
      f"rc={r.returncode} {r.stderr[:150]}")
check("does not refetch when the cache is fresh", "fetching" not in r.stderr, r.stderr[:120])
check("highest score is listed first",
      r.stdout.find("closed-top") < r.stdout.find("open-big"), r.stdout[:200])
check("rows with no score are skipped", "no-score" not in r.stdout)
check("prints the CC-BY attribution every run", "Epoch AI" in r.stdout, r.stdout[-150:])

# --- reasoning-effort variants: one row per (model, effort), effort shown ----
# "alpha" has a bare row and two effort rows. "open_llama_7b" is a real model id
# whose underscore is not an effort suffix. "allefforts" carries every effort word
# the script splits off, so a word that drops out of the list fails here.
EFFORT_CACHE = make_cache(EFFORT_ROWS)
r = run("--limit", "50", cache=EFFORT_CACHE)
rows = table_rows(r.stdout)
header = next((ln.split() for ln in r.stdout.splitlines() if ln.split()[:1] == ["model"]), [])
check("the table has an effort column between model and score",
      header == ["model", "effort", "score", "access"], r.stdout[:200])
check("effort variants stay separate rows",
      sorted(t[1] for t in rows if t[0] == "alpha") == ["default", "high", "low"],
      f"rows={rows[:6]}")
check("effort column carries the suffix, and default when there is none",
      sorted((t[1], t[2]) for t in rows if t[0] == "alpha")
      == [("default", "145.00"), ("high", "150.00"), ("low", "140.00")],
      f"rows={rows[:6]}")
check("every effort word the script knows is split off",
      sorted(t[1] for t in rows if t[0] == "allefforts")
      == sorted(["high", "low", "medium", "xhigh", "max", "minimal", "none", "unknown"]),
      f"rows={rows}")
check("an underscore that is not an effort suffix stays in the model id",
      [t[:2] for t in rows if t[0].startswith("open")] == [["open_llama_7b", "default"]],
      f"rows={rows}")
r2 = run("--model", "open_llama", "--limit", "50", cache=EFFORT_CACHE)
check("--model finds a model whose id has a non-effort underscore",
      table_rows(r2.stdout) == [["open_llama_7b", "default", "100.00", "OPEN"]], r2.stdout[:200])
r2 = run("--model", "alpha", "--limit", "50", cache=EFFORT_CACHE)
check("--model still matches every effort row of a model",
      sorted((t[0], t[1]) for t in table_rows(r2.stdout))
      == [("alpha", "default"), ("alpha", "high"), ("alpha", "low")], r2.stdout[:200])

# --- FINDING-002: a bad --limit must not leak a traceback -------------------
for bad in ("abc", "0", "-5", "3.5"):
    r = run("--limit", bad, cache=CACHE)
    ok = (r.returncode == 1
          and "must be a positive integer" in r.stderr
          and "Traceback" not in (r.stdout + r.stderr))
    check(f"--limit {bad!r} is rejected cleanly, no traceback", ok,
          f"rc={r.returncode} err={r.stderr[:120]}")

# --- FINDING-003: --open on a measure with no accessibility column ----------
r = run("--measure", "coding", "--open", cache=CACHE)
check("--open without accessibility data explains itself",
      r.returncode != 0 and "not available for measure" in r.stderr,
      f"rc={r.returncode} err={r.stderr[:160]}")
check("--open failure does NOT claim nothing matched",
      "nothing matched" not in r.stderr.lower(), r.stderr[:160])
check("--open failure names a measure that does work",
      "capabilities" in r.stderr, r.stderr[:160])

# --- --open works where the column exists ----------------------------------
r = run("--open", cache=CACHE)
check("--open returns only open-weights models",
      r.returncode == 0 and "open-big" in r.stdout and "closed-top" not in r.stdout,
      r.stdout[:200])

# --- other argument handling ------------------------------------------------
r = run("--measure", "nonsense", cache=CACHE)
check("unknown --measure is rejected with a hint",
      r.returncode != 0 and "unknown measure" in r.stderr and "--list" in r.stderr,
      r.stderr[:150])

r = run("--model", "open-small", cache=CACHE)
check("--model filters to matching names",
      r.returncode == 0 and "open-small" in r.stdout and "closed-top" not in r.stdout,
      r.stdout[:200])

r = run("--model", "zzz-no-such-model", cache=CACHE)
check("--model with no match says so without a traceback",
      r.returncode != 0 and "Traceback" not in (r.stdout + r.stderr), r.stderr[:150])

r = run("--bogus-flag", cache=CACHE)
check("an unknown flag is rejected", r.returncode == 1 and "unknown argument" in r.stderr,
      r.stderr[:150])

r = run("--list", cache=CACHE)
check("--list names every supported measure",
      all(m in r.stdout for m in ("capabilities", "coding", "terminal",
                                  "aider", "agentic", "reasoning")), r.stdout[:250])

# --help must be complete AND clean. The previous assertion checked only that
# "--open" appeared, which was true while the output simultaneously leaked
# `set -euo pipefail` and omitted --limit. A test named for more than it checks
# turns an unverified area into an apparently verified one.
r = run("--help", cache=CACHE)
check("--help exits 0", r.returncode == 0, r.stderr[:150])

# Every flag the parser accepts, taken from the script itself rather than a
# hand-kept list -- so a new flag cannot be added without appearing in help.
script_src = (ROOT / "scripts" / "benchmarks.sh").read_text(encoding="utf-8")
# Slice to the END of the while loop ("\ndone"), not to the first "esac":
# the --limit branch contains a NESTED case/esac, so splitting on esac cut the
# parser short and silently covered only the first three flags. Caught by
# printing what the extraction actually found.
parser = script_src.split("while [ $# -gt 0 ]", 1)[-1].split("\ndone", 1)[0]
# Only the case labels, i.e. tokens followed by ) or | -- not flag names that
# appear inside help text or comments within the loop.
accepted = sorted({tok for tok in re.findall(r"(--[a-z-]+)\s*[)|]", parser)
                   if tok not in ("--help",)})
assert len(accepted) >= 6, f"flag extraction looks broken: {accepted}"
missing_from_help = [f for f in accepted if f not in r.stdout]
check("--help documents every flag the parser accepts", not missing_from_help,
      f"accepted={accepted} missing={missing_from_help}")

leaked = [tok for tok in ("set -euo", "esac", "shift 2", '"$0"', "exit 0")
          if tok in r.stdout]
check("--help leaks no shell syntax", not leaked, f"leaked: {leaked}")

check("--help names the real cache variable",
      "BENCHMARKS_CACHE" in r.stdout and "CALL_LOCAL_CACHE" not in r.stdout,
      r.stdout[-200:])

# --help completeness was enforced against the parser; DOCUMENTATION
# completeness was not, and that is the whole reason --limit and --refresh
# reached no reader for a release while being fully implemented, validated and
# help-documented. Same extraction, aimed at the reference the skill tells the
# agent to load. README.md and docs/index.html are summary and marketing
# surfaces and are deliberately exempt -- completeness is the contract only
# where a reader goes to look a flag up.
#
# A bare `flag in doc` substring is NOT enough, and this was caught by
# deliberately deleting the --limit row from the reference table: the check
# stayed GREEN, because the sentence introducing the table names --limit too.
# Prose about a flag is not documentation of a flag. Anchor to the shape each
# surface actually uses -- a table cell in the reference, a command line in the
# manual -- so only the real entry satisfies it.
DOC_SURFACES = (
    ("references/benchmarks.md", "| `{flag}"),      # a row in the flag table
    ("docs/MANUAL.md",           "benchmarks.sh {flag}"),   # a runnable example
)
for doc_rel, shape in DOC_SURFACES:
    doc = (ROOT / doc_rel).read_text(encoding="utf-8")
    undoc_flags = [f for f in accepted if shape.format(flag=f) not in doc]
    check(f"{doc_rel} documents every flag the parser accepts", not undoc_flags,
          f"accepted={accepted} missing={undoc_flags} (looking for {shape!r})")

# --- missing values must read like this script, not like bash ---------------
# `${2:?...}` answered these with "benchmarks.sh: line 45: 2: --measure needs a
# value": a positional parameter the user never typed, plus a line number that
# drifts with every edit above it.
for flag in ("--measure", "--model", "--limit"):
    r = run(flag, cache=CACHE)
    ok = (r.returncode == 1
          and f"benchmarks.sh: {flag} needs a value" in r.stderr
          and "line " not in r.stderr
          and "Traceback" not in (r.stdout + r.stderr))
    check(f"{flag} with no value is rejected in the script's own voice", ok,
          f"rc={r.returncode} err={r.stderr.strip()[:120]!r}")

# --- a measure whose file is absent from the cache --------------------------
r = run("--measure", "terminal", cache=CACHE)
check("a missing measure file is reported, not a traceback",
      r.returncode != 0 and "Traceback" not in (r.stdout + r.stderr)
      and "not in the cache" in r.stderr, r.stderr[:160])

# --- measures whose CSV has no mean_score column --------------------------
# The real terminalbench file scores in "Accuracy mean" and aider in "Percent
# correct". Reading only mean_score crashed both with KeyError.
for measure, fname, col in (("terminal", "terminalbench_external.csv", "Accuracy mean"),
                            ("aider", "aider_polyglot_external.csv", "Percent correct")):
    d = make_cache()
    (d / fname).write_text(f"Model version,{col},Organization\nalpha_high,0.61,TestOrg\n",
                           encoding="utf-8")
    r = run("--measure", measure, cache=d)
    check(f"--measure {measure} reads its {col!r} column",
          r.returncode == 0 and "alpha" in r.stdout and "Traceback" not in r.stderr,
          (r.stdout + r.stderr)[-200:])

# --- every measure the script advertises must be documented -----------------
docs = (ROOT / "references" / "benchmarks.md").read_text(encoding="utf-8")
# Look for each value in a `--measure` table cell, not just anywhere in the
# file: "terminal" and "capabilities" also appear inside CSV filenames, so a
# bare substring search passes while the flag stays undocumented.
undocumented = [m for m in ("capabilities", "coding", "terminal", "aider",
                            "agentic", "reasoning") if f"| `{m}`" not in docs]
check("every supported --measure value is documented as a flag value",
      not undocumented, f"undocumented: {undocumented}")
check("the --open limitation is documented",
      "--open` only works with `capabilities`" in docs
      or "--open** only works with `capabilities`" in docs
      or "only works with `capabilities`" in docs)

shutil.rmtree(CACHE, ignore_errors=True)
shutil.rmtree(EFFORT_CACHE, ignore_errors=True)

print()
bad = [n for n, ok in results if not ok]
if bad:
    print(f"FAIL: {len(bad)}/{len(results)} - {'; '.join(bad)}")
    sys.exit(1)
print(f"PASS: {len(results)} benchmarks.sh checks")
