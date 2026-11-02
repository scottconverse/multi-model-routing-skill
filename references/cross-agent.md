# Cross-agent routing — Claude Code, Codex, Antigravity

How Claude Code, the host this skill runs in, reaches the other agent systems
on the machine and their models. Codex and Antigravity (`agy`) are backends
Claude calls out to. If you are Codex or Antigravity running this skill, you are
one of those backends: read the sections that describe your own CLI as
reference, and read the rest as how Claude Code will call you.

**Two kinds of claim live here, and they age differently.** What a *call*
proved — latency, token cost, whether a bridge actually works — was measured on
2026-08-08 and the receipt is noted inline. What a *listing* offers is a
photograph, and the Codex listing was re-read on 2026-10-24 through
`scripts/codex_models.sh --list` and the Antigravity one on 2026-09-23 through `agy models`; every model table below takes its names from
one of those, or from a committed capture of one under `tests/fixtures/`. A
listing is not a call: only a real request proves a model accepts work.

---

## 1. The fleets are different — that's the point

No single agent system reaches all these models. Routing across systems is how
you reach a model your own harness doesn't offer.

| System | CLI | Reaches |
|---|---|---|
| **Claude Code / Cowork** | `claude` | Claude tiers (Opus/Sonnet/Haiku) + any Anthropic-compatible endpoint |
| **Codex** | `codex` | the slugs `scripts/codex_models.sh --list` prints — **9** on 2026-10-24 (roles in [codex.md](./codex.md)) — + **local models via `--oss`** |
| **Ollama daemon** | HTTP at `http://127.0.0.1:11434` | two halves in one listing: this machine's models (plain tags, free, private) and **Ollama Cloud** models (`:cloud` tags, somebody else's metal, billed per token to your Ollama credit) |
| **Antigravity** | `agy` | whatever `agy models` prints today: Gemini tiers, GPT-OSS, and a second path to Claude models on a separate meter (Sep 23 capture: `tests/fixtures/agy-models-list.txt`) |
| **Selected local engine** | HTTP or native CLI | engine with the largest usable local model inventory |

On the Sep 23 listing Antigravity was the only route to **Gemini** and to
**GPT-OSS**, and it offered a second, separately-billed path to Claude models.
If Claude quota is tight, check whether `agy models` still lists a Claude model
and use it as a different meter. Do not name one from memory.

---

## 2. Antigravity (`agy`)

Locate `agy` first: try it on PATH (`command -v agy` / `Get-Command agy`); if
it is not there, ask the user where it is installed. Do not assume a path. An
earlier version of this file hard-coded one machine's install path. On
2026-10-24 neither `Get-Command agy` nor a 4-level search of `%LOCALAPPDATA%`
and `~/.gemini` for `agy*.exe` found it, so that path was machine-specific and
stale.

### Discovery — first-class, unlike Codex

```bash
agy models     # lists model IDs + display names
agy agents     # lists agents
```

**`agy models` is authoritative and free.** Run it to learn what Antigravity
offers, and do not treat any model name in this file as a current fact. Codex
has no equivalent; its closest is the cache read by `codex_models.sh`.

What it printed on one machine on **2026-09-23** is committed as
`tests/fixtures/agy-models-list.txt` (14 ids; a dated capture, not today's list). Re-run the command before trusting a slug from it more than a
month on.

### Headless calls

```bash
agy -p "prompt" --model gemini-3.6-flash-low
```

*Verified: returned `ANTIGRAVITY-OK` in **4.5 s**, exit 0. Fastest backend on
this machine — faster than Codex (34 s) and faster than a cold local model.*

**All 11 models the list carried on 2026-08-08 were verified** with live calls
that day — every one exercised, not read off `agy models`. The 8 that are still
there on 2026-09-23, and their round trips:

| Model | Round trip |
|---|---|
| `gemini-3.6-flash-low` / `-medium` / `-high` | 4–4.5 s |
| `gemini-3.1-pro-low` / `-high` | 7 s |
| a Claude Sonnet-class model | 5 s |
| a Claude Opus-class thinking model | **8 s** |
| `gpt-oss-120b-medium` | 5 s |

Three of the eleven are **gone from the live list** as of 2026-09-23: every
`gemini-3.5-flash-*` tier. Their rows were removed rather than dated, because a
latency table's whole use is telling you what to reach for now. Nothing here
replaced them by guesswork either — the same listing now carries
`gemini-3.7-flash-*` and `gemini-3.8-flash-*`, **newer tiers this file has
never called**, so measure one before trusting it.

On that Sep 23 listing a Claude model answered in 8 s **on a meter separate
from Claude quota**, useful when Claude usage is running tight. Whether
`agy models` still offers one is a question for the live command.

The Gemini tiers are close enough in latency that the `-high`/`-medium`/`-low`
suffix should be chosen on reasoning depth, not speed — the exception was one
60 s cold start, so budget for a slow first call per model.

### Which model for which job

Run `agy models` first — this maps *tiers*, not exact IDs, because Google
renames and adds tiers over time the same way OpenAI does (see `codex.md`'s §1
for the identical caveat on that side). Apply this reasoning to whatever the
live list actually contains:

| Job | Tier | Why |
|---|---|---|
| Bulk grunt work, high volume | a Flash `-low`/`-medium` tier | Cheapest, fastest (~4 s here), and the tier Google positions for exactly this. |
| Work needing deeper reasoning, still routine | a Flash `-high` tier or Gemini Pro `-low` | One step up without paying Pro's full cost. |
| Genuinely hard reasoning, multi-step | Gemini Pro `-high` | The deepest tier Antigravity reaches on the Gemini side. |
| Claude-quality output, Claude quota tight | a Claude model, if `agy models` lists one | Same model family, **different meter**; useful when Claude usage is running tight. Confirm it is offered today. |
| Free, open-weights, no quota concern at all | `gpt-oss-120b-*` | Zero cost on any meter; the only free tier this backend reaches. |

This is a starting heuristic, not a locked mapping — it exists so a choice gets
made without re-deriving it from zero, not to replace judgment when a job's
shape is genuinely ambiguous.

### Structured output — the best batch surface here

```bash
agy -p "Classify this record: ..." --model gemini-3.6-flash-low \
    --output-format json --json-schema schema.json
```

`--json-schema` **requires** `--output-format json` or `stream-json`, or it
errors out. The reply carries a parsed `structured_output` object plus a full
`usage` receipt:

```json
{"status":"SUCCESS","structured_output":{"language":"python","severity":"high"},
 "duration_seconds":2.1,
 "usage":{"input_tokens":27203,"output_tokens":360,"thinking_tokens":336,"total_tokens":27563}}
```

*Verified 2026-08-08: schema honored, 2.1 s.*

⚠️ **Note the 27,203 input tokens for a one-line prompt.** Antigravity injects
a large system prompt on every call. It's fast and structured, but not cheap
per item — for very large batches, weigh that against a local model.

### Other flags

`--effort low|medium|high` · `--mode accept-edits|plan` · `--output-format
text|json|stream-json` · `--add-dir` · `--continue` / `--conversation <id>` ·
`--sandbox` · `--print-timeout` (default 5m) · `--dangerously-skip-permissions`
(don't).

---

## 3. Codex driving local models — free, with one hard constraint

```bash
codex exec --oss --local-provider <ENGINE> -m <MODEL> -s read-only \
  --skip-git-repo-check --ephemeral "task"
```

*Verified: returned `CODEX-OSS-OK`, 9,479 tokens, 2 m 11 s, **zero API cost**.*

Claude Code can hand work to this; if you are Codex, it is your own `--oss` mode. It gives Codex's agent loop, tooling and sandboxing running on free local
weights. Query the installed CLI's live help for accepted
`--local-provider` values and pass the engine selected by the local inventory
rule.

**The constraint: the local model MUST support thinking.**

```
ERROR: "qwen2.5:7b" does not support thinking
```

`qwen2.5:7b` fails. `gemma4:e4b` works. Check capabilities before routing —
Use the selected engine's live model metadata to verify the required
capabilities, including `thinking` when the agent loop requires it.

**Two harmless warnings you can ignore:**
- `failed to refresh available models: missing field 'models'` — Codex expects
  `{"models":…}` while another compatible endpoint returns `{"data":…}`.
  Cosmetic.
- `Model metadata for <x> not found. Defaulting to fallback metadata` — expected
  for local models.

---

## 4. Claude *calling* local models works. Claude *running on* one doesn't.

Keep these apart — they get conflated constantly.

| | Works? |
|---|---|
| Claude **calls** a local model (`scripts/call_local.sh`) | ✅ **Yes — this is the skill's core path.** Proven repeatedly with receipts: real classifications, real prose tasks, both backends. |
| Claude Code **runs on** a local model (`ANTHROPIC_BASE_URL`) — replacing its own inference backend | ❌ No, in practice |

Everything below concerns only the second row. Documented so nobody re-derives
it — and so nobody reads it as "Claude can't use local models," which is false.

```bash
ANTHROPIC_BASE_URL=http://localhost:PORT \
ANTHROPIC_AUTH_TOKEN=local-dummy \
ANTHROPIC_MODEL=<MODEL> \
claude -p "..."
```

What testing established on 2026-08-08:

- **The protocol is fine.** Pointed at a logging mock, `claude -p` completed
  normally. It sends `POST /v1/messages?beta=true` with `system`, `metadata`,
  `thinking`, `context_management`, `output_config`, and `stream`.
- **The tested compatible local endpoint accepted every one of those fields** —
  all returned HTTP 200 when tested individually.
- **But it never completes.** Two runs, `qwen2.5:7b` and `gemma4:e4b`, killed
  at 4 and 5 minutes with no output.
- **Cause: prompt-processing time.** A ~10k-token system prompt costs **41.8 s
  cold** on an 8B model (3.1 s warm, once prompt-cached). Claude Code's real
  system prompt with tool schemas is larger, and it makes 4+ calls per turn.

**Use `scripts/call_local.sh` instead** for local work — you control the prompt
size, so you don't pay a 40-second tax per call. Revisit this only with a much
faster local model or far smaller system prompt.

---

## 5. MCP is the interop bus — verified working

**`codex mcp-server`** makes Codex an MCP server over stdio, so any MCP client
(Claude Code, Cowork, Antigravity) can drive Codex as a native tool instead of
shelling out and scraping stdout.

*Verified by raw stdio handshake 2026-08-08:* protocol `2025-06-18`, serverInfo
`codex-mcp-server` v0.145.0, exposing two tools — **`codex`** (run a session)
and **`codex-reply`** (continue a thread by id).

### Wiring Antigravity → Codex

Antigravity reads `~/.gemini/config/mcp_config.json`, using the standard
`mcpServers` shape (same as its own plugins):

```json
{
  "mcpServers": {
    "codex": {
      "command": "<absolute path to codex.exe>",
      "args": ["mcp-server"],
      "env": {}
    }
  }
}
```

**Use the absolute path to the real executable, not the `codex` shim.** On
Windows the PATH entry is a `.cmd` wrapper, which stdio MCP clients frequently
fail to spawn. The real binary lives under
`…\npm\node_modules\@openai\codex\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\bin\codex.exe`.

*Verified end-to-end 2026-08-08:* after writing that config, Antigravity
reported `codex` and `codex-reply` among its MCP tools, and a live run —
Antigravity → MCP → Codex → reply — returned in **17.9 s**. The bridge works;
it isn't theoretical.

Note that a tool call through the bridge spends **Codex** quota, not
Antigravity's. Routing through MCP changes which meter you're on — that's a
feature, but be deliberate about it.

### Wiring the reverse direction: Codex → another ecosystem's tools

`codex mcp` manages the servers Codex itself reaches:

```bash
codex mcp list                       # what Codex can already reach
codex mcp add <name> -- <command>    # stdio server
codex mcp add <name> --url <URL> --bearer-token-env-var <VAR>   # HTTP server
codex mcp get <name> / remove <name>
```

*Verified 2026-08-08:* adding Antigravity's Chrome DevTools MCP server to
Codex —

```bash
codex mcp add chrome-devtools -- npx -y chrome-devtools-mcp@latest
```

⚠️ Note the tension with the shim warning above: on Windows `npx` *is* a `.cmd`
wrapper. It worked here — Codex spawns it fine — but if a registration using
`npx` silently produces no tools, that's the first thing to replace with an
absolute path to `node` plus the package's entry script.

— made **20+ browser-automation tools** visible to Codex in a live run
(`click`, `type_text`, `fill`, `take_screenshot`, `list_network_requests`,
`list_console_messages`, `performance_stop_trace`, `new_page`, `emulate`, …),
confirmed in 21.8 s. A tool server built for one agent ecosystem is reusable by
another; MCP is the common denominator.

### Claude Code → Codex

```bash
claude mcp add codex --scope user -- "<absolute path to codex.exe>" mcp-server
```

*Verified 2026-08-08:* `claude mcp list` reports `codex … ✔ Connected`. This is
the most useful direction day to day — it lets a Claude session hand work to
Codex as a native tool rather than shelling out and parsing stdout.

**All three directions are proven on this machine:**

| Direction | Mechanism | Evidence |
|---|---|---|
| Claude Code → Codex | `claude mcp add` | `✔ Connected` |
| Antigravity → Codex | `~/.gemini/config/mcp_config.json` | live call returned in 17.9 s |
| Codex → Chrome DevTools | `codex mcp add` | 20+ tools listed in 21.8 s |

⚠️ **MCP registration is per-agent, not global.** Adding a server to Codex does
NOT make it appear in Antigravity or Claude Code. Each keeps its own config —
`~/.codex/config.toml`, `~/.gemini/config/mcp_config.json`, `~/.claude.json` —
and each must be wired separately. There is no shared registry.

What you do get is reuse of the server *itself*: the same MCP binary serves
every client, so the second and third registrations are a one-line command
rather than new work. Budget one registration per agent you actually route to,
and never assume a tool is present just because another agent has it — check
first, or the call fails at runtime.

## 6. Where this skill is installed

This skill is for Claude Code only. Each other harness gets its own routing
skill, so nothing here installs into Codex, Antigravity or DeepSeek Harness.

| Install | Skills directory |
|---|---|
| Claude Code, user | `~/.claude/skills/claude-model-routing-1024/` |
| Claude Code, one project | `<project>/.claude/skills/claude-model-routing-1024/` |

```bash
python3 install.py                 # ~/.claude/skills
python3 install.py --project DIR   # DIR/.claude/skills
python3 install.py --list          # show what would happen, change nothing
```

`--skills-dir DIR` installs into `DIR/claude-model-routing-1024` for a
destination the list does not name, such as a throwaway home or a CI job.
`--project DIR` and `--skills-dir DIR` are mutually exclusive, so neither can
silently win. If an old `multi-model-routing` folder sits beside the new one,
the installer says so and leaves it for you to remove.

⚠️ **Never assume a skill is installed because it is installed somewhere.**
Check the directory before relying on it. This file once asserted that
`workflowwright` was present in two harnesses "on this machine". It was in
none of them, and the claim shipped to every other machine as fact.

Antigravity has its own plugins, separate from skills, in
`~/.gemini/config/plugins/`. Which plugins a machine carries varies per
install, so list that directory rather than assuming.

---

## 7. Picking a system

| Need | Go to | Why |
|---|---|---|
| Fastest structured batch item | **`agy` + `--json-schema`** | 2–4 s, schema-validated, receipts included |
| Free bulk work | **local via `call_local.sh`** | no quota at all |
| Free *agentic* work | **`codex --oss`** | agent loop on local weights — needs a thinking-capable model |
| Gemini, or GPT-OSS 120B | **`agy`** | only local route to them |
| Claude on a different meter | **`agy --model <a Claude id from agy models>`** | separate billing from your Claude quota, if still offered |
| Serious code review | **`codex review -c model="<slug>" --uncommitted`** | `codex review` rejects `-m` (its `--help` lists no such flag); pick the slug from [codex.md](./codex.md) |
