# SPDX-License-Identifier: MIT
"""Pick a bash the suites can actually use, and prove it before handing it over.

All four suites in this directory shell out to a shipped .sh script, and all four
used to resolve bash the same way: take `bash` from PATH unless its *path string*
contains "system32" or "windowsapps", else fall back to Git for Windows. That
heuristic is a guess about a file's location standing in for the question that
actually matters -- can this bash read the script I am about to hand it?

It cannot. Reproduced on this machine by putting a WSL launcher on PATH under a
path with neither word in it (copying System32\\wsl.exe to bash.exe elsewhere is
enough; WSL installs the same launcher under System32 and as a store alias):

    /bin/bash: C:/Users/scott/Desktop/Code/wfw-deepseek/routing/scripts/
               call_local.sh: No such file or directory

which reads like a missing script, so the next person goes looking for the script.
The script was there; the bash could not see C:/ paths at all. Every suite failed
this way, and three of the four reported it as a failed assertion on something
unrelated (`FAIL: 1/34 - every shipped script (3) is syntactically valid bash`).

So: candidates are still ordered the same way, the cheap name filter is still
first, but nothing is returned until it has read a real Windows path. A bash that
cannot is named in the skip message along with what to do about it, rather than
failing 300 lines later with a message about the wrong file.
"""
import os
import pathlib
import shutil
import subprocess
import sys

# How long one candidate gets to answer the probe. Git Bash answers in
# milliseconds; the ceiling is here for a launcher that has to start a VM.
PROBE_TIMEOUT = 30


def _probe(bash, path):
    """True if `bash` can read `path` given as an ordinary Windows path.

    The probe is the whole point of this module, so it tests the exact capability
    the suites need -- open a file by the path we are about to pass -- rather than
    something adjacent like "the file exists and is executable".
    """
    try:
        proc = subprocess.run(
            [bash, "-c", 'test -r "$1"', "_", path],
            capture_output=True, timeout=PROBE_TIMEOUT,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0


def _looks_like_wsl_shim(path):
    """The WSL launcher and the store's alias, rejected without spawning them.

    Cheap and first, because asking them costs a VM start and cannot succeed: the
    launcher re-tokenizes the command line POSIX-style and knows nothing about
    drive letters. Being a name test, it is a filter and not the guard -- the
    guard is _probe, which catches the same launcher reached by any other route.
    """
    lowered = str(path).lower()
    return "system32" in lowered or "windowsapps" in lowered


def _candidates():
    """(path, why-it-was-rejected) pairs, best first, ending with the fallbacks."""
    seen = []
    out = []

    def add(path, why=None):
        if not path or path in seen:
            return
        seen.append(path)
        out.append((path, why))

    override = os.environ.get("WORKFLOW_BASH")
    if override:
        # The same knob the generated runner documents for step scripts, so a
        # machine that needs one has one setting to make rather than two. It is
        # the *only* candidate: an override that silently loses to a fallback is
        # not an override, and the failure below says so.
        return [(override, None)]

    if os.name != "nt":
        add("bash")
        return out

    found = shutil.which("bash")
    if found and not _looks_like_wsl_shim(found):
        add(found)
    elif found:
        add(found, "the WSL launcher, which cannot read C:/ paths")

    git = shutil.which("git")
    if git:
        root = pathlib.Path(git).resolve().parent.parent
        for sub in ("bin/bash.exe", "usr/bin/bash.exe"):
            cand = root / sub
            if cand.is_file():
                add(str(cand))

    for base in filter(None, (os.environ.get("ProgramFiles"),
                              os.environ.get("ProgramFiles(x86)"))):
        for sub in ("Git/bin/bash.exe", "Git/usr/bin/bash.exe"):
            cand = pathlib.Path(base) / sub
            if cand.is_file():
                add(str(cand))
    return out


def _probe_target(probe):
    """The path the candidate must be able to read, as bash sees it."""
    if probe is None:
        probe = pathlib.Path(__file__).resolve().parent
    # as_posix(): a backslashed path is swallowed as escapes by msys bash's own
    # command-line re-parse ("C:\Users" -> "C:Users"), which is a different bug
    # with the same symptom.
    return pathlib.Path(probe).resolve().as_posix()


def find_bash(what, probe=None):
    """A bash that can read `probe`, or None with the reasons printed.

    `what` names the caller in the message ("call_local.sh needs a POSIX bash"),
    so a skip says which check did not run and why the machine could not run it.
    """
    target = _probe_target(probe)
    tried = []
    for candidate, rejected in _candidates():
        if rejected:
            tried.append(f"  {candidate} - {rejected}")
            continue
        if _probe(candidate, target):
            return candidate
        tried.append(f"  {candidate} - started, but could not read {target}")

    override = os.environ.get("WORKFLOW_BASH")
    if override:
        print(f"WORKFLOW_BASH is set to {override!r}, which cannot read {target}.",
              file=sys.stderr)
        print("Unset it, or point it at a bash that understands Windows paths "
              r"(for example C:\Program Files\Git\bin\bash.exe).", file=sys.stderr)
        sys.exit(2)

    # One stream, in order: a half-interleaved diagnosis reads as two unrelated
    # messages and the reader stops at the first.
    print(f"SKIP: no bash found that can read {target}; {what}")
    for line in tried or ["  no bash candidate was found at all"]:
        print(line)
    print("Install Git for Windows, or set WORKFLOW_BASH to a bash that "
          "understands Windows paths.")
    return None


def bash_or_skip(what, probe=None):
    """find_bash, exiting 0 with the SKIP line the gate escalates on.

    A machine with no usable bash is a real absence, not a failure of the thing
    under test, so these suites stay runnable there -- but the absence is always
    announced. The gate reads that SKIP line and refuses to count it as a pass
    unless it is told the tool is missing on purpose.
    """
    found = find_bash(what, probe)
    if found is None:
        sys.exit(0)
    return found
