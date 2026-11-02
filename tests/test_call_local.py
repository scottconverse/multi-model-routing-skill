# SPDX-License-Identifier: MIT
"""Smoke-test call_local.sh against mock local-LLM servers.

Covers the happy paths plus every failure mode found in the 2026-08-08 audit:
dialect fallback (404 and 405), empty replies, error bodies served with HTTP
200, null OpenAI content, and stalled servers.

Run: python3 tests/test_call_local.py (from the skill root or anywhere).
"""
import json
import os
import tempfile
import pathlib
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from bash_for_tests import bash_or_skip  # noqa: E402  (path set just above)

# as_posix() so the path survives being handed to bash on Windows, where
# backslashes would be swallowed as escapes ("C:\Users" -> "C:Users").
# Identical to str() on Linux/macOS.
SCRIPT = (pathlib.Path(__file__).resolve().parent.parent / "scripts" / "call_local.sh").as_posix()


def find_bash():
    """Locate a bash that can reach this script and our localhost servers.

    The resolution lives in bash_for_tests.py, shared with the other three
    suites, and it *proves* the candidate can read SCRIPT before returning it.
    Being on PATH is not enough: a WSL launcher reached by any route other than
    a System32 path string passed the old name check and then reported
    "No such file or directory" for a C:/ path that was right there. That
    launcher is also wrong here for a second reason -- under WSL2 its
    127.0.0.1 is a different loopback than the mock servers below bind to --
    so the fallback to Git Bash is the point, not the consolation prize.
    """
    return bash_or_skip("call_local.sh needs a POSIX bash", SCRIPT)


BASH = find_bash()

ANTHROPIC_OK = {"content": [{"type": "text", "text": "OK-anthropic"}],
                "usage": {"input_tokens": 5, "output_tokens": 3}}
OPENAI_OK = {"choices": [{"message": {"content": "OK-openai"}}],
             "usage": {"prompt_tokens": 5, "completion_tokens": 3}}


def make(messages_status, messages_body=None, chat_body=None, stall=False):
    """Build a handler: how /v1/messages behaves, and what /v1/chat/completions returns."""
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
            assert req["messages"][0]["role"] == "user"
            if stall:
                threading.Event().wait(120)   # accept, then never answer
                return
            if self.path == "/v1/messages":
                if messages_status == 200:
                    return self.reply(200, messages_body)
                return self.reply(messages_status, {"error": {"message": "nope"}})
            if self.path == "/v1/chat/completions":
                return self.reply(200, chat_body)
            self.reply(404, {})

        def reply(self, code, obj):
            # bytes are sent verbatim -- a proxy answering 200 with an HTML error
            # page. Anything else is JSON, encoded UTF-8 with non-ASCII left alone,
            # because that is what a real server sends; escaped \uXXXX is pure
            # ASCII and would make the decoding question unaskable.
            data = (obj if isinstance(obj, bytes)
                    else json.dumps(obj if obj is not None else {},
                                    ensure_ascii=False).encode("utf-8"))
            self.send_response(code)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass
    return H


def serve(port, handler):
    srv = HTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def run(port, env=None, max_tokens="100", prompt="hi", stdin=None, model="m"):
    full = None
    if env:
        import os
        full = {**os.environ, **env}
    # encoding="utf-8" explicitly: text=True alone decodes the child's pipe with
    # the LOCALE codepage (cp1252 on Windows). The script pins its own stdout to
    # UTF-8, so a reply with an accent in it would come back as mojibake and a
    # correct script would look broken.
    return subprocess.run([BASH, SCRIPT, f"http://127.0.0.1:{port}", model, prompt, max_tokens],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180, env=full, input=stdin)


class EchoHandler(BaseHTTPRequestHandler):
    """Reports the prompt it received, so tests assert on what ARRIVED."""
    def do_POST(self):
        n = int(self.headers.get("content-length", 0))
        got = json.loads(self.rfile.read(n))["messages"][0]["content"]
        body = {"content": [{"type": "text",
                             "text": f"LEN={len(got)} NL={got.count(chr(10))} "
                                     f"HEAD={got[:12]} TAIL={got[-12:]}"}],
                "usage": {"input_tokens": 1, "output_tokens": 1}}
        data = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


CASES = [
    (18811, make(200, ANTHROPIC_OK)),                       # anthropic happy path
    (18812, make(404, chat_body=OPENAI_OK)),                # 404 -> openai fallback
    (18813, make(405, chat_body=OPENAI_OK)),                # 405 -> openai fallback
    (18814, make(200, {"content": [], "usage": {"input_tokens": 9, "output_tokens": 0}})),
    (18815, make(200, {"type": "error", "error": {"message": "overloaded"}})),
    (18816, make(404, chat_body={"choices": [{"message": {"content": None}}]})),
    (18817, make(200, stall=True)),                         # accepts, never replies
]
for port, handler in CASES:
    serve(port, handler)

# --- happy paths ------------------------------------------------------------
r = run(18811)
assert r.returncode == 0 and r.stdout.strip() == "OK-anthropic", (r.stdout, r.stderr)
assert "[receipt] in=5 out=3" in r.stderr, r.stderr

r = run(18812)
assert r.returncode == 0 and r.stdout.strip() == "OK-openai", (r.stdout, r.stderr)
assert "[receipt] in=5 out=3" in r.stderr, r.stderr

# --- regressions from the 2026-08-08 audit ----------------------------------
# 405 must fall back too, not just 404.
r = run(18813)
assert r.returncode == 0 and r.stdout.strip() == "OK-openai", ("405 fallback", r.stdout, r.stderr)

# An empty reply is a failure (exit 2), never an empty success.
r = run(18814)
assert r.returncode == 2, ("empty reply must exit 2", r.returncode, r.stdout, r.stderr)
assert r.stdout.strip() == "", r.stdout
assert "empty" in r.stderr.lower(), r.stderr
assert "[receipt] in=9 out=0" in r.stderr, ("receipt still emitted", r.stderr)

# HTTP 200 carrying an error body must be named, not a KeyError traceback.
r = run(18815)
assert r.returncode == 1, (r.returncode, r.stderr)
assert "overloaded" in r.stderr, r.stderr
assert "Traceback" not in r.stderr, ("must not leak a traceback", r.stderr)

# null OpenAI content must not print the string "None" as the answer.
r = run(18816)
assert r.returncode == 2, (r.returncode, r.stdout, r.stderr)
assert "None" not in r.stdout, r.stdout

# A stalled server must not hang forever.
r = run(18817, env={"CALL_LOCAL_TIMEOUT": "3", "CALL_LOCAL_CONNECT_TIMEOUT": "2"})
assert r.returncode == 1, (r.returncode, r.stderr)
assert "timed out" in r.stderr.lower(), r.stderr

# --- a large prompt must not have to fit in argv --------------------------
# A literal prompt is capped by the OS: curl reports "Argument list too long"
# past ~32k here, and a .cmd shim caps the whole command line near 8k. A batch
# caller passing a real log needs a path that isn't argv. Assert on what the
# SERVER received, not on exit status — a truncated prompt would still exit 0.
serve(18818, EchoHandler)

BIG = "\n".join(f"2026-08-09 line {i} ERROR padding padding padding" for i in range(4000))
assert len(BIG) > 200_000, len(BIG)

r = run(18818, prompt="-", stdin=BIG)
assert r.returncode == 0, ("stdin prompt failed", r.returncode, r.stderr[-400:])
assert f"LEN={len(BIG)}" in r.stdout, ("stdin prompt did not arrive intact",
                                       len(BIG), r.stdout.strip()[:200])
assert f"NL={BIG.count(chr(10))}" in r.stdout, ("newlines lost", r.stdout.strip()[:200])

with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                 encoding="utf-8") as fh:
    fh.write(BIG)
    big_path = fh.name
try:
    r = run(18818, prompt=f"file:{pathlib.Path(big_path).as_posix()}")
    assert r.returncode == 0, ("file: prompt failed", r.returncode, r.stderr[-400:])
    assert f"LEN={len(BIG)}" in r.stdout, ("file: prompt did not arrive intact",
                                           r.stdout.strip()[:200])
finally:
    os.unlink(big_path)

# the literal positional form must still behave exactly as before
r = run(18818, prompt="hello world")
assert r.returncode == 0 and "LEN=11" in r.stdout, ("literal prompt regressed",
                                                    r.stdout.strip()[:200])

# a missing @file is an error, not a prompt literally named "@missing"
r = run(18818, prompt="file:/nonexistent/prompt.txt")
assert r.returncode == 1 and "no such prompt file" in r.stderr, (r.returncode, r.stderr[:200])

# --- CALL_LOCAL_DIALECT --------------------------------------------------
# A gateway picks its dialect per MODEL, not per server: OpenCode Zen answers
# /v1/messages with 401/400 for free models while /v1/chat/completions works.
# `auto` correctly refuses to fall back on those codes (a 400 is usually a real
# bad request), so the caller states the dialect when it knows.
serve(18819, make(200, {"type": "error", "error": {"message": "wrong dialect"}}, OPENAI_OK))

# auto: /v1/messages answers 200-with-an-error-body, so no fallback happens
r = run(18819)
assert r.returncode == 1 and "wrong dialect" in r.stderr, ("auto must not fall back here",
                                                           r.returncode, r.stderr[:200])
# openai: skip the Anthropic probe entirely and the call succeeds
r = run(18819, env={"CALL_LOCAL_DIALECT": "openai"})
assert r.returncode == 0 and r.stdout.strip() == "OK-openai", ("forced openai dialect",
                                                               r.stdout, r.stderr[:200])
# anthropic: forced, so it must NOT silently fall back
r = run(18819, env={"CALL_LOCAL_DIALECT": "anthropic"})
assert r.returncode == 1, ("forced anthropic must not fall back", r.returncode, r.stdout)
# an unknown value is rejected rather than guessed at
r = run(18819, env={"CALL_LOCAL_DIALECT": "sideways"})
assert r.returncode == 1 and "must be auto" in r.stderr, r.stderr[:200]

# --- the eight behaviours no copy of this seam used to defend ---------------
# A cross-seam mutation survey (wfw-triad/outputs/A2-mutation-survey.md §3) found
# S4, S5, S7, S8, S11, S12, S15 and S16 surviving the mutation on BOTH this script
# and WorkflowWright's openai-compat driver: de-duplicating to either copy would
# have left them defended by nothing. Both copies ship, so both are bound. The
# WorkflowWright half is tests/test_backends.py in the enclosing repository.

class BodyEchoHandler(BaseHTTPRequestHandler):
    """Reports the model and max_tokens the request carried, so the check is on
    what ARRIVED rather than on what the caller meant to send."""

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
        text = (f"MODEL={req.get('model')} MAX={req.get('max_tokens')} "
                f"HAS_MAX={'max_tokens' in req}")
        data = json.dumps({"content": [{"type": "text", "text": text}],
                           "usage": {"input_tokens": 1, "output_tokens": 1}}).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


# S4 and S5. A dropped ceiling leaves the server's own default in force, and a
# dropped or substituted model id still returns a 200 and a plausible answer --
# on both counts only the request itself can show it.
serve(18821, BodyEchoHandler)
r = run(18821, max_tokens="777", model="qwen3:cloud")
assert r.returncode == 0, ("body echo failed", r.returncode, r.stderr[-300:])
assert "MODEL=qwen3:cloud" in r.stdout, ("S5: requested model id did not arrive",
                                         r.stdout.strip()[:200])
assert "MAX=777" in r.stdout and "HAS_MAX=True" in r.stdout, (
    "S4: max_tokens did not arrive", r.stdout.strip()[:200])

# S7. Reasoning and tool-use blocks arrive in the same content list as the answer;
# joining them in turns hidden reasoning into the recorded reply. The second block
# is the decoy: a non-text type carrying a `text` key, so a missing filter gives a
# WRONG answer rather than merely an odd one.
serve(18822, make(200, {"content": [
    {"type": "thinking", "thinking": "SECRET-REASONING"},
    {"type": "reasoning", "text": "SECRET-DECOY"},
    {"type": "tool_use", "name": "read_file", "input": {"path": "/etc/passwd"}},
    {"type": "text", "text": "the answer"},
]}))
r = run(18822)
assert r.returncode == 0, ("S7 case failed", r.returncode, r.stderr[-300:])
assert r.stdout.strip() == "the answer", ("S7: only text blocks are the answer",
                                          r.stdout.strip()[:200])

# S8. A non-list `content` is no blocks, not something to iterate. Without the
# guard, `for b in 42` raises TypeError and the traceback replaces the diagnostic.
serve(18823, make(200, {"content": 42}))
r = run(18823)
assert r.returncode == 2, ("S8: non-list content must be a clean empty reply",
                           r.returncode, r.stdout[:200])
assert "Traceback" not in r.stderr, ("S8: must not leak a traceback", r.stderr[-300:])

# S11. A 200 carrying no usable OpenAI reply is a failure naming the shape; an
# exception out of the reader takes the caller's bookkeeping with it. Three
# shapes, because they raise three different exceptions inside the reader and a
# guard that catches only one of them still ends the run in a traceback: an empty
# choices LIST (IndexError), a choice with no message (KeyError), and choices
# that is not a list at all (TypeError).
for port, body, shape in ((18824, {"choices": []}, "empty choices list"),
                          (18828, {"choices": [{}]}, "choice with no message"),
                          (18829, {"choices": "nope"}, "choices is not a list")):
    serve(port, make(200, body))
    r = run(port)
    assert r.returncode == 1, (f"S11 ({shape}): malformed reply must fail",
                               r.returncode, r.stdout[:200])
    assert "malformed OpenAI-format response" in r.stderr, (shape, r.stderr[-300:])
    assert "Traceback" not in r.stderr, (f"S11 ({shape}): must not leak a traceback",
                                         r.stderr[-300:])

# S12. The key list is the whole diagnostic: a gateway answering {"detail": ...}
# is otherwise indistinguishable from a broken script.
serve(18825, make(200, {"detail": "not a chat completion"}))
r = run(18825)
assert r.returncode == 1, (r.returncode, r.stderr[-200:])
assert "unrecognized response shape (keys: detail)" in r.stderr, r.stderr[-300:]

# S15. A proxy in front of the model answers 200 with an HTML page; the caller has
# to be told that, not handed a JSON exception.
serve(18826, make(200, b"<html><body>503 Service Unavailable</body></html>"))
r = run(18826)
assert r.returncode == 1, ("S15: non-JSON 200 must fail", r.returncode, r.stdout[:200])
assert "not JSON" in r.stderr, r.stderr[-300:]
assert "Traceback" not in r.stderr, ("S15: must not leak a traceback", r.stderr[-300:])

# S16. Models answer in their own language. Read through the console's codepage
# (cp1252 here) a paid-for reply becomes mojibake or dies after the HTTP 200.
# The expected text is decoded from ASCII escapes rather than written out: this
# file is scanned by test_install.py for string literals a cp437 console could
# not print, and the check is right to flag one even here, where the value is
# only ever compared and never printed.
UTF8_ANSWER = json.loads(
    r'"caf\u00e9 \u2014 na\u00efve \u2713 5\u20ac"')

serve(18827, make(200, {"content": [{"type": "text", "text": UTF8_ANSWER}]}))
r = run(18827)
assert r.returncode == 0, ("S16 case failed", r.returncode, r.stderr[-300:])
assert r.stdout.strip() == UTF8_ANSWER, ("S16: reply decoded as UTF-8",
                                         r.stdout.strip()[:200])

# --- CALL_LOCAL_EFFORT ------------------------------------------------------
class EffortHandler(BaseHTTPRequestHandler):
    """Records every request body it receives. With reject_effort set, a request
    carrying an effort field gets a 400 that names the field, as a strict
    endpoint would; the same request without it succeeds."""
    reject_effort = False

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers.get("content-length", 0))))
        self.server.seen.append((self.path, req))
        has = "output_config" in req or "reasoning_effort" in req
        if self.reject_effort and has:
            field = "output_config" if "output_config" in req else "reasoning_effort"
            return self.reply(400, {"error": {"message": f"Unknown field: {field}"}})
        self.reply(200, ANTHROPIC_OK if self.path == "/v1/messages" else OPENAI_OK)

    def reply(self, code, obj):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


class RejectingEffortHandler(EffortHandler):
    reject_effort = True


def serve_recording(port, handler):
    srv = serve(port, handler)
    srv.seen = []
    return srv


eff_ok = serve_recording(18831, EffortHandler)
eff_400 = serve_recording(18832, RejectingEffortHandler)
OAI = {"CALL_LOCAL_DIALECT": "openai"}
ANT = {"CALL_LOCAL_DIALECT": "anthropic"}

# unset: no effort field in either dialect, receipt says default
for env in (OAI, ANT):
    eff_ok.seen.clear()
    r = run(18831, env=env)
    assert r.returncode == 0, ("effort unset", env, r.stderr[-300:])
    assert len(eff_ok.seen) == 1, eff_ok.seen
    (_, req), = eff_ok.seen
    assert "reasoning_effort" not in req and "output_config" not in req, ("unset must send nothing", req)
    assert "effort=default" in r.stderr, r.stderr

# openai dialect sends reasoning_effort, and the receipt shows it
eff_ok.seen.clear()
r = run(18831, env={**OAI, "CALL_LOCAL_EFFORT": "low"})
assert r.returncode == 0, r.stderr[-300:]
(path, req), = eff_ok.seen
assert path == "/v1/chat/completions" and req["reasoning_effort"] == "low", (path, req)
assert "output_config" not in req, req
assert "[receipt] in=5 out=3 effort=low" in r.stderr, r.stderr

# anthropic dialect sends output_config.effort, and the receipt shows it
eff_ok.seen.clear()
r = run(18831, env={**ANT, "CALL_LOCAL_EFFORT": "xhigh"})
assert r.returncode == 0, r.stderr[-300:]
(path, req), = eff_ok.seen
assert path == "/v1/messages" and req["output_config"] == {"effort": "xhigh"}, (path, req)
assert "reasoning_effort" not in req, req
assert "[receipt] in=5 out=3 effort=xhigh" in r.stderr, r.stderr

# a 400 naming the field: exactly one retry without it, a warning, and a
# receipt that says default because that is what actually ran
for env, field in ((ANT, "output_config"), (OAI, "reasoning_effort")):
    eff_400.seen.clear()
    r = run(18832, env={**env, "CALL_LOCAL_EFFORT": "high"})
    assert r.returncode == 0, ("400 retry", env, r.returncode, r.stderr[-300:])
    assert len(eff_400.seen) == 2, ("exactly one retry", [q for _, q in eff_400.seen])
    assert field in eff_400.seen[0][1] and field not in eff_400.seen[1][1], eff_400.seen
    assert "warning" in r.stderr and "effort dropped" in r.stderr, r.stderr
    assert "effort=default" in r.stderr, r.stderr

# a 400 that does not name the field is a real failure: no retry
eff_ok2 = serve_recording(18833, make(400))
r = run(18833, env={**ANT, "CALL_LOCAL_EFFORT": "high"})
assert r.returncode == 1 and "dropped" not in r.stderr, (r.returncode, r.stderr[-300:])

# an invalid value is a usage error and never reaches the server
eff_ok.seen.clear()
r = run(18831, env={**OAI, "CALL_LOCAL_EFFORT": "turbo"})
assert r.returncode == 1 and "CALL_LOCAL_EFFORT must be" in r.stderr, (r.returncode, r.stderr[-300:])
assert not eff_ok.seen, "invalid effort must not send a request"
for good in ("low", "medium", "high", "xhigh", "max", "none", "minimal"):
    r = run(18831, env={**OAI, "CALL_LOCAL_EFFORT": good})
    assert r.returncode == 0 and f"effort={good}" in r.stderr, (good, r.stderr[-200:])

print("PASS: anthropic, openai 404-fallback, 405-fallback, empty-reply, "
      "error-body, null-content, stall-timeout, big-prompt-stdin, "
      "big-prompt-file, literal-prompt, missing-prompt-file, "
      "dialect-auto, dialect-openai, dialect-anthropic, dialect-invalid, "
      "request-carries-model-id, request-carries-max-tokens, "
      "only-text-blocks-are-the-answer, "
      "non-list-content-is-no-blocks, malformed-openai-reply, "
      "unrecognized-shape-names-keys, non-json-200-body, utf8-reply, "
      "effort-unset, effort-openai, effort-anthropic, effort-400-retry, "
      "effort-invalid, effort-in-receipt")
