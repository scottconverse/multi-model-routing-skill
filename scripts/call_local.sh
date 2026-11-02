#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Scott Converse
#
# call_local.sh — one-shot prompt against a compatible local LLM endpoint.
#
# Tries the Anthropic-format endpoint (/v1/messages) first; if the server says
# it does not serve that endpoint (404/405/501), falls back to the OpenAI-format
# endpoint (/v1/chat/completions). Prints the model's reply on stdout and a
# "[receipt] in=<n> out=<n>" token-usage line on stderr — keep the receipt as
# evidence the call actually happened.
#
# Usage:
#   call_local.sh <base-url> <model> <prompt|-|file:PATH> [max_tokens]
#
# The prompt may be given three ways. Use `-` or `file:PATH` for anything large:
# a literal argument has to fit in the OS argv limit, which a real batch input
# will exceed (curl reports "Argument list too long" past ~32k on Windows, and
# a .cmd shim caps the whole command line near 8k).
#
# Examples:
#   call_local.sh <base-url> <model> "Reply with exactly: OK" 512
#   call_local.sh <base-url> <model> file:prompt.txt 2048
#   cat big.log | call_local.sh <base-url> <model> - 2048
#
# Exit codes:
#   0  reply on stdout
#   1  transport, HTTP, or parse failure (details on stderr)
#   2  server replied 200 but the visible text was empty — see below
#
# Note: max_tokens defaults to 1024. Reasoning-style models spend hidden
# tokens before visible output, so values under ~500 can come back with
# nothing visible. That is reported as a failure (exit 2), never as an empty
# success — a batch caller must not record "" as a valid answer.
#
# Timeouts: CALL_LOCAL_CONNECT_TIMEOUT (default 5s) to establish the
# connection and CALL_LOCAL_TIMEOUT (default 300s) for the whole call. A
# server that accepts the connection and then stalls will not hang this script
# forever. Raise CALL_LOCAL_TIMEOUT for genuinely long generations.
#
# Reasoning effort: set CALL_LOCAL_EFFORT to low, medium, high, xhigh, max,
# none or minimal to ask for that effort. Unset (the default) sends nothing and
# the model runs at its own default. OpenAI dialect sends `reasoning_effort`;
# Anthropic dialect sends `output_config: {"effort": ...}`. If the server
# answers 400 and names the field, the call is retried once without it and a
# warning goes to stderr. The receipt line ends with effort=<value|default>,
# the effort that was actually sent.
#
# Privacy: this sends <prompt> to whatever <base-url> you give it. The name
# says "local" but nothing here enforces it — point it at a remote host and
# your prompt goes to that host. Keep it on localhost for private material.

set -euo pipefail

BASE="${1:?usage: call_local.sh <base-url> <model> <prompt|-|file:PATH> [max_tokens]}"
MODEL="${2:?missing <model>}"
PROMPT_ARG="${3:?missing <prompt> (use - for stdin, or file:PATH)}"
MAX_TOKENS="${4:-1024}"

EFFORT="${CALL_LOCAL_EFFORT:-}"
case "$EFFORT" in
    ""|low|medium|high|xhigh|max|none|minimal) ;;
    *)
        echo "call_local.sh: CALL_LOCAL_EFFORT must be low, medium, high, xhigh, max, none or minimal (got '$EFFORT')" >&2
        exit 1
        ;;
esac

CONNECT_TIMEOUT="${CALL_LOCAL_CONNECT_TIMEOUT:-5}"
TIMEOUT="${CALL_LOCAL_TIMEOUT:-300}"

RESP_FILE=$(mktemp)
PROMPT_FILE=$(mktemp)
BODY_FILE=$(mktemp)
BODY_ANTH=$(mktemp)
BODY_OAI=$(mktemp)
trap 'rm -f "$RESP_FILE" "$PROMPT_FILE" "$BODY_FILE" "$BODY_ANTH" "$BODY_OAI"' EXIT

# Get the prompt onto disk without it ever passing through argv or the
# environment. Both have hard ceilings that a batch caller hits with a real
# input: on Windows curl refuses a body over ~32k with "Argument list too
# long", and a .cmd shim caps the whole command line at ~8k. Reading a file or
# stdin has no such limit.
# NOTE: the file sigil is `file:PATH`, deliberately NOT `@PATH`. Git Bash on
# Windows expands a leading @ as a *response file* before the script ever runs:
# `@p.txt` containing "alpha beta gamma" arrives as three separate arguments,
# which silently shifts every later argument. Verified 2026-08-09.
case "$PROMPT_ARG" in
    -)  cat > "$PROMPT_FILE" ;;                        # prompt on stdin
    file:*)
        src="${PROMPT_ARG#file:}"
        [ -f "$src" ] || { echo "call_local.sh: no such prompt file: $src" >&2; exit 1; }
        cat "$src" > "$PROMPT_FILE" ;;
    *)  printf '%s' "$PROMPT_ARG" > "$PROMPT_FILE" ;;  # literal, as before
esac

MODEL="$MODEL" MAX_TOKENS="$MAX_TOKENS" EFFORT="$EFFORT" \
PROMPT_FILE="$PROMPT_FILE" BODY_FILE="$BODY_FILE" \
BODY_ANTH="$BODY_ANTH" BODY_OAI="$BODY_OAI" python3 -c '
import json, os, sys

raw = os.environ["MAX_TOKENS"]
try:
    max_tokens = int(raw)
except ValueError:
    sys.exit("call_local.sh: max_tokens must be an integer, got %r" % raw)

with open(os.environ["PROMPT_FILE"], encoding="utf-8") as f:
    prompt = f.read()

body = {
    "model": os.environ["MODEL"],
    "max_tokens": max_tokens,
    "messages": [{"role": "user", "content": prompt}],
}
effort = os.environ["EFFORT"]
# Three bodies: the plain one (also the retry body), and one per dialect with
# the effort field added. With no effort all three are identical.
variants = {"BODY_FILE": body, "BODY_ANTH": dict(body), "BODY_OAI": dict(body)}
if effort:
    variants["BODY_ANTH"]["output_config"] = {"effort": effort}
    variants["BODY_OAI"]["reasoning_effort"] = effort
for key, obj in variants.items():
    with open(os.environ[key], "w", encoding="utf-8") as f:
        json.dump(obj, f)
'

# Echoes "<http_code> <curl_exit>". curl's exit status has to ride along in
# stdout: the caller reads this through a command substitution, so a global
# set in here would not survive the subshell.
do_post() {
    local path="$1" code rc=0 out secs
    shift
    # --data-binary @FILE, never -d "$BODY": passing the body as an argument is
    # what hits the OS argv ceiling on a large prompt.
    # time_total rides along so the caller can tell a CONNECT timeout from a
    # whole-call timeout: curl reports exit 28 for both, and naming the wrong
    # knob sends someone to raise a limit that was never the problem.
    out=$(curl -sS -o "$RESP_FILE" -w '%{http_code} %{time_total}' \
        --connect-timeout "$CONNECT_TIMEOUT" --max-time "$TIMEOUT" \
        -X POST "$BASE$path" -H 'content-type: application/json' "$@" \
        --data-binary "@$BODY_USE") || rc=$?
    code="${out%% *}"; secs="${out##* }"
    echo "${code:-000} $rc ${secs:-0}"
}

# post_dialect <anthropic|openai>: POST with the effort field when one was
# asked for. Sets CODE, CURL_RC, SECS and EFFORT_SENT in the caller's shell
# (do_post runs in a subshell, so it cannot). If the server answers 400 and
# the body names the effort field, retry once without it and say so.
post_dialect() {
    local d="$1" path hdr=()
    if [ "$d" = anthropic ]; then
        path=/v1/messages; BODY_USE="$BODY_ANTH"; hdr=(-H 'anthropic-version: 2023-06-01')
    else
        path=/v1/chat/completions; BODY_USE="$BODY_OAI"
    fi
    EFFORT_SENT="${EFFORT:-default}"
    read -r CODE CURL_RC SECS <<<"$(do_post "$path" ${hdr[@]+"${hdr[@]}"})"
    if [ -n "$EFFORT" ] && [ "$CODE" = 400 ] && grep -Eqi 'effort|output_config' "$RESP_FILE"; then
        echo "call_local.sh: warning: server rejected effort ($d dialect, HTTP 400); retrying without it, effort dropped" >&2
        BODY_USE="$BODY_FILE"; EFFORT_SENT=default
        read -r CODE CURL_RC SECS <<<"$(do_post "$path" ${hdr[@]+"${hdr[@]}"})"
    fi
}

# CALL_LOCAL_DIALECT: auto (default) | anthropic | openai
#
# `auto` probes /v1/messages then falls back. That is right for a local server,
# which either serves a dialect or doesn't. For a gateway where the dialect
# depends on the model, the caller states the dialect when it knows.
DIALECT="${CALL_LOCAL_DIALECT:-auto}"

case "$DIALECT" in
    openai)
        post_dialect openai
        ;;
    anthropic)
        post_dialect anthropic
        ;;
    auto)
        post_dialect anthropic
        # 404, 405 and 501 all mean "this server doesn't serve that endpoint" —
        # try the OpenAI dialect before giving up. Matching only 404 would
        # strand us on servers that answer an unknown path with 405. Anything
        # else is a genuine failure and retrying would just obscure it.
        case "$CODE" in
            404|405|501) post_dialect openai ;;
        esac
        ;;
    *)
        echo "call_local.sh: CALL_LOCAL_DIALECT must be auto, anthropic or openai" >&2
        exit 1
        ;;
esac

if [ "$CODE" != "200" ]; then
    case "$CURL_RC" in
        28)  # Which ceiling did we hit? If we gave up around the connect
             # timeout, the connection never opened -- a different problem and
             # a different knob than a slow generation.
             if python3 -c "import sys;sys.exit(0 if float('${SECS:-0}') < float('$CONNECT_TIMEOUT')+1 else 1)" 2>/dev/null; then
                 echo "call_local.sh: could not connect to $BASE within ${CONNECT_TIMEOUT}s (host unreachable, or raise CALL_LOCAL_CONNECT_TIMEOUT)" >&2
             else
                 echo "call_local.sh: timed out after ${TIMEOUT}s talking to $BASE (raise CALL_LOCAL_TIMEOUT)" >&2
             fi ;;
        6|7) echo "call_local.sh: no server reachable at $BASE" >&2 ;;
        0)   echo "call_local.sh: HTTP $CODE from $BASE" >&2 ;;
        *)   echo "call_local.sh: curl failed (exit $CURL_RC) talking to $BASE" >&2 ;;
    esac
    cat "$RESP_FILE" >&2 || true
    exit 1
fi

EFFORT_SENT="$EFFORT_SENT" python3 - "$RESP_FILE" <<'PY'
import json, os, sys

# encoding is explicit because Python follows the locale otherwise, and on a
# Windows console that is cp1252. The two writers above already pin utf-8; this
# reader did not, so any reply containing an em-dash, a smart quote or an accent
# died with UnicodeDecodeError after a successful HTTP 200 -- intermittently,
# depending on what the model happened to write. JSON is utf-8 by definition.
with open(sys.argv[1], encoding="utf-8") as f:
    try:
        d = json.load(f)
    except json.JSONDecodeError as e:
        sys.exit(f"call_local.sh: HTTP 200 but the body is not JSON ({e})")

if not isinstance(d, dict):
    sys.exit(f"call_local.sh: unexpected JSON top level: {type(d).__name__}")

# A 200 can still carry an error body. Say so plainly rather than dying on a
# missing key further down and blaming the wrong dialect.
if "content" not in d and "choices" not in d:
    err = d.get("error")
    if err is not None:
        msg = err.get("message") if isinstance(err, dict) else err
        sys.exit(f"call_local.sh: server returned an error: {msg}")
    sys.exit(f"call_local.sh: unrecognized response shape (keys: {', '.join(sorted(d))})")

if "content" in d:  # Anthropic format
    blocks = d["content"] if isinstance(d["content"], list) else []
    text = "".join(b.get("text", "") for b in blocks
                   if isinstance(b, dict) and b.get("type") == "text")
    u = d.get("usage", {})
    receipt = f"[receipt] in={u.get('input_tokens')} out={u.get('output_tokens')}"
else:  # OpenAI format
    try:
        # content is None on tool-call and filtered responses; treat as empty
        # rather than printing the string "None" as if it were the answer.
        text = d["choices"][0]["message"]["content"] or ""
    except (IndexError, KeyError, TypeError) as e:
        sys.exit(f"call_local.sh: malformed OpenAI-format response ({e})")
    u = d.get("usage", {})
    receipt = f"[receipt] in={u.get('prompt_tokens')} out={u.get('completion_tokens')}"

# Receipt first, so it survives even when the reply itself turns out empty.
receipt += " effort=" + os.environ.get("EFFORT_SENT", "default")
print(receipt, file=sys.stderr)

if not text.strip():
    # ASCII only: cmd.exe defaults to cp437, which has no em dash, and a
    # UnicodeEncodeError here would replace a clear diagnostic with a traceback.
    print("call_local.sh: server replied 200 but the visible text was empty - "
          "raise max_tokens (reasoning models spend hidden tokens first)",
          file=sys.stderr)
    sys.exit(2)

# The reply is the MODEL's text, not ours, so the ASCII-only rule that governs
# our own messages cannot apply to it -- it routinely contains em dashes, smart
# quotes and emoji. Windows stdout defaults to cp1252 (or cp437 under cmd.exe),
# neither of which can encode those, so this print died with UnicodeEncodeError
# AFTER a successful HTTP 200 and a printed receipt: the work was done, paid for
# in wall clock, and thrown away at the last line. errors="replace" degrades a
# stray glyph instead of losing the whole reply.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass  # not reconfigurable (very old Python, or a wrapped stream)

print(text)
PY
