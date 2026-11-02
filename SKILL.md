---
name: claude-model-routing-1024
description: >-
  Claude Code only. Use when a request repeats one operation across many
  items -- summarizing every log or document in a folder, reformatting every
  file in a directory, tagging or classifying hundreds of rows or reviews,
  sweeping a codebase for TODOs, generating dozens of test records ("every
  file", "all of them", a folder path, or a count like "200 reviews"). Use it
  before reading the files or writing code. Also use it when choosing which
  Claude model and effort a subagent should run at, when work should leave the
  Claude meter (a local model on Ollama or LM Studio, Ollama Cloud, OpenCode
  Zen, Codex/GPT, Antigravity/Gemini), or when asked what models this machine
  can reach. Skip it for one item you can finish faster than you could brief
  a worker, for architecture or security review, and for prose written in the
  owner's voice.
---

# CLAUDE Model Routing 1024

This skill is for **Claude Code as the host**. You, the session model,
coordinate. For each step, decide one of three things:

1. **Do it yourself.** The default when the work is smaller than the brief and
   the review would be.
2. **Hand it to a Claude subagent** at a named model and effort.
3. **Send it off the Claude meter** to a local model, Ollama Cloud, OpenCode
   Zen, Codex or Antigravity.

A handoff costs a brief, a wait and a review. Route only when the work saves
more than that. Nothing here is a reason to route a five-minute job.

## Tiers

A tier names an intent: how much capability a step needs, and whose meter it
may spend. The resolver on this machine answers each tier with a concrete
backend, model, effort and endpoint.

| Tier | Intent | Default answer | Meter |
|---|---|---|---|
| `planner` | plan, judge, audit, named hard problems | Claude Opus 5.5, effort high | Claude subscription |
| `implementer` | everyday implementation | Claude Sonnet 5.5, effort medium | Claude subscription |
| `worker` | bounded coding and mechanical work | Claude Haiku 5.5, effort xhigh for code | Claude subscription |
| `cloud` | metered, somebody else's metal | an **Ollama Cloud** `:cloud` model behind the local Ollama daemon | **Ollama credit, per token** |
| `local` | free, private, this machine | whatever the local engine serves | nothing |

**Never guess a tier's answer. Ask.** One command, no network spend, no tokens:

```bash
python3 scripts/tier_resolve.py --tier all --json --no-smoke
```

It reads each source's own listing (the CLI's `--help`, the daemon's model
list) and sends no prompt to any model. It finds the Ollama daemon by trying
`127.0.0.1:11434` and `[::1]:11434` and accepting only an address whose reply
identifies Ollama; another server on the port is rejected by name. A tier this
machine cannot answer is **refused by name, with the fix**. It never falls back
to a default, because a silent fallback spends a different meter and still
looks like success. WorkflowWright's scaffolder calls the same script, so a
live session and a generated workflow resolve a tier the same way.

OpenCode Zen and Antigravity are reachable but sit in no tier. Name them
explicitly when only they fit (Zen: free; Antigravity: the only route to
Gemini and GPT-OSS).

## Claude subagents: model and effort together

Pass both on every Agent call: `model` (`haiku`, `sonnet`, `opus`, `fable`) and
`effort` (`low` to `max`). The tool's own enum is the live list of models.
Model and effort are one choice: the same model at a different effort is a
different worker with a different cost.

Defaults, as of 2026-10-24. "Measured" means the owner's repository benchmark
of that date: 4 tickets, strict acceptance.

| Job | Default | Evidence |
|---|---|---|
| Bounded coding, cheapest that works | Haiku 5.5, xhigh | Measured: passed all four, $0.21116, the cheapest configuration that did |
| Mechanical bulk with no code (renames, tagging, format conversion) | Haiku 5.5, medium | Advice only; not measured |
| Everyday implementation | Sonnet 5.5, medium | Measured: passed all four, fastest full pass at 298.5 s, $0.78224 |
| Named hard problem | Opus 5.5, high | Measured: passed all four, $2.47943 |
| Writing that must sound like the owner | Opus | Advice only |

`references/tier-preferences.json` holds the same defaults with a source, a
date and an evidence tag on each entry. When a new model or a new benchmark
arrives, change that file, not this table's habits.

**A "the model got worse" report is a reason to re-run the benchmark, not to
reroute.** Change a default only on a new measurement.

**Delegate what, never how.** Give a subagent the outcome, the constraints,
the files it may touch and what "done" looks like. Don't hand it the URL, the
query or a numbered procedure. If you find yourself writing step 3, you are
doing the work twice. Cap every fan-out, track every agent, and never
fire-and-forget.

## When a worker's output fails review: diagnose, then escalate

Name the failure before choosing the fix. Don't retry the same worker at the
same setting a third time.

| Failure | Action |
|---|---|
| Too shallow: missed a step, skimmed, stopped early | Same model, one effort step up |
| Beyond the model: wrong approach after a full effort | The next model tier up |
| Context too big or lost: forgot the brief, mixed up files | Split the task, or hand off with a packet |

Every escalation carries a **handoff packet**: the task, what was tried, the
failing evidence (test output, the diff, the reviewer's note) and the files
touched. The next worker starts from the packet, not from zero.

The owner's standing rule for DeepSeek workers on Ollama Cloud: they run at
**low** effort unless the owner approves more.

## Rank options by cost per accepted item

The cheapest call is not the cheapest result. A worker that is cheap per call
but fails review twice costs three calls and your review time. Rank a route by
what it cost to get an item **accepted**.

Keep a **receipt ledger** for every routed batch: one JSON line per item in
`routing-ledger.jsonl` beside the batch output, with

`date, item, harness, model, effort, tokens_in, tokens_out, retries, review_passes, accepted`

`scripts/call_local.sh` prints a `[receipt]` line on stderr with the model,
effort and token counts; copy its fields in. For Claude subagents, take the
usage the Agent result reports. A claim that a backend did work is backed by a
receipt, never by memory.

Long inputs can cross a vendor price step: the Oct 24 benchmark's price code
charges Haiku more above 100K input tokens and Codex double above 272K. Those
two rules are from that code and have not been checked against the vendors'
pricing pages. Check the page before a batch that size.

## A second model audits only a named risk

Send work to a second model for review only when you can name the risk it
checks: a security-sensitive change, a claim the owner will act on, a result
your own lineage keeps getting wrong. Codex is the usual second lineage
(`codex review`, `references/codex.md`). An audit with no named risk is
spend without a question.

## Batch rules

1. **Cap the work per item, and split big batches.** A worker that gets 40
   items in one brief does the first 10 well.
2. **Absence claims name the probe.** A worker writes "grep for X in Y found
   none", never "Y has no X".
3. **Re-check every positive verdict that decides something** before acting
   on it.
4. **Workers write their output to files** (`-o` for `codex exec`, a named
   path for subagents), not only to their final message.

## Files in this skill and when to read them

- `references/local-notes.md`: read at the start of every run, before probing or routing anything.
- `references/local-notes.example.md`: read only when `references/local-notes.md` does not exist (fresh clone), to copy it into place.
- `references/discovery-and-model-choice.md`: read when `references/local-notes.md` does not exist (fresh-clone setup), and before picking a model to pull when no installed model fits (rough fit guide).
- `references/local-backends.md`: read before the first local engine call in a session, and before choosing a local model size against RAM.
- `references/backend-calls.md`: read before the first Ollama Cloud, OpenCode Zen or Antigravity (`agy`) call in a session, for the exact commands, prices, the off-peak window and measured numbers.
- `references/codex.md`: read before routing any work to Codex (model roles, `codex review` syntax, `exec` flags).
- `references/cross-agent.md`: read before concluding a model is unavailable, before using `agy` flags beyond the basic call, and before registering an MCP bridge.
- `references/benchmarks.md`: read before quoting or comparing any benchmark number, or for the CC-BY attribution text.
- `references/routing-lessons.md`: read only before trying to run Claude Code itself on local weights via `ANTHROPIC_BASE_URL`.
- `scripts/tier_resolve.py`: run to answer any tier, before the first routed call.
- `scripts/call_local.sh`: run for every compatible local engine, Ollama Cloud or OpenCode Zen call, including the one-word smoke test.
- `scripts/benchmarks.sh`: run before any tier assignment or model ranking claim, instead of recalling a ranking.
- `scripts/codex_models.sh`: run with `--list` before trusting a Codex model slug you have not used recently.

**The model backends this skill reaches, cheapest meter first.** The first two
are free, the third is metered per token, and the rest spend a subscription:

1. **Local model engine** — free and private: the engine on this machine that
   serves the model the task needs, called with `scripts/call_local.sh`.
2. **OpenCode Zen** — free cloud models, no key and no account; in no tier, so
   name it. Same script, `CALL_LOCAL_DIALECT=openai`. The model list behind
   its names is `tests/fixtures/opencode-zen-models.json`, captured with
   `curl -s https://opencode.ai/zen/v1/models` on 2026-09-23; re-run the
   command for today's list.
3. **Ollama Cloud** — the `cloud` tier: `:cloud` models behind the local Ollama
   daemon, billed per token to your Ollama credit, half price off-peak.
4. **Claude subagents** — the `planner`, `implementer` and `worker` tiers, on
   your Claude subscription. The Agent tool's `model` and `effort`.
5. **Codex CLI** — your ChatGPT quota, and the usual second lineage for a
   named-risk audit. `references/codex.md` picks the model by role.
6. **Antigravity** (`agy`) — in no tier: Gemini, GPT-OSS 120B, and Claude on a
   meter of its own. `agy models` lists what it has.

## Before anything else: read the local notes

Read `references/local-notes.md`. It holds this machine's facts (which Codex
model has quota, where CLIs live, what was measured here). Every entry carries
an as-of date. Treat anything over a month old as a hypothesis, and re-probe
before relying on it.

If it does not exist, read `references/discovery-and-model-choice.md` for
fresh-clone setup.

Two more files beside it are machine-specific and read by
`scripts/tier_resolve.py`:

- `references/local-excludes` (git-ignored) — glob patterns, one per line,
  for local model ids no general tier may load (another harness's private
  profiles, ids with their own context settings). A matching id is rejected
  with the file and line that did it, never dropped silently. The template,
  `references/local-excludes.example`, excludes nothing.
- `references/tier-preferences.json` — per tier, an ordered list of preferred
  model names, each with its effort, source, date and evidence tag. Discovery
  decides what exists; this only orders it, so a name the machine lacks is
  skipped, never invented.

## Routing rule

Two axes, cost and privacy. **Cost decides most calls.**

- **Cost, cheapest meter first:**
  1. **`local`** — free and private.
  2. **OpenCode Zen, named** — free, no key, no account. Its free models
     sometimes outscore paid options lower on this list.
  3. **`cloud`** — Ollama Cloud, billed per token. Cheap is not free: check
     the price in `references/backend-calls.md` before a large batch, run work
     that can wait in the off-peak window, and never quote a dollar figure a
     receipt did not compute.
  4. **`worker`, `implementer`** — Claude subscription quota. A trivial prompt
     is still thousands of tokens.
  5. **`planner`** — reserved for judgment, architecture, security-sensitive
     work, final review and push.
  Codex and Antigravity are separate subscription meters. Use them when that
  meter has room and the job fits, or when only they reach the model.

- **Privacy, stated honestly.** Only local engines keep data on the machine.
  Everything else is somebody's cloud, including Claude: this conversation
  already goes to Anthropic, Codex goes to OpenAI, Antigravity to Google, Zen
  to OpenCode and its upstream, Ollama Cloud to Ollama. The real line is
  **account-bound versus anonymous**: Claude, Codex, Antigravity and Ollama
  Cloud run under the owner's accounts; Zen's free tier is anonymous. Secrets,
  credentials, private client code and anything the owner said not to share
  go to **local models only**; ask first if unsure.

- **Open source first.** Where an open-weights model can do the job, prefer
  it. On the open data (`scripts/benchmarks.sh --open`), leading open-weights
  models score above several paid tiers. ⚠️ "Open weights" means downloadable,
  not runnable here: check its size against free RAM
  (`references/local-backends.md`). A big open model reached over an API is
  **not private**.

Local and cloud model output is raw material. It never ships unreviewed: you,
or a Claude subagent, review it before it counts.

**Tier assignments are claims about capability. Ground them.** Run
`scripts/benchmarks.sh` instead of recalling a ranking. It pulls Epoch AI's
open benchmark data (CC-BY, no key) and keeps one row per model and effort:

```bash
scripts/benchmarks.sh --open              # best open-weights models
scripts/benchmarks.sh --measure coding    # code work specifically
scripts/benchmarks.sh --model deepseek    # one family, every effort level
```

A measured result on this machine outranks a leaderboard: use the data to
pick what to *try*, and a receipt to decide what to *keep*. Never invent a
score.

## Pick the local model by task fit, then the engine that serves it

Don't hard-code an engine. List each local engine's models with its own
command or API. Pick the model that fits the task (coding, vision, long
context, embeddings) and the hardware; then use the engine that serves it. If
two engines serve a fitting model, prefer the simpler healthy call path. Cache
the inventory for the session; don't rank engines by brand or by a stale
notes file.

## Discover lazily, prove before claiming

Probe a backend only when about to route work to it, and cache the result for
the session.

| Backend | Probe | Healthy looks like |
|---|---|---|
| Each local engine | Its live model-list command or API | Reachable model list |
| Ollama Cloud | `python3 scripts/tier_resolve.py --tier cloud --json --no-smoke` | A chosen `:cloud` model and the address used |
| OpenCode Zen | `GET https://opencode.ai/zen/v1/models` | JSON list, no key sent |
| Codex CLI | `codex doctor` | active model, auth mode, install health |
| Antigravity | find `agy` on PATH (or ask the owner where it is), then `agy models` | model IDs and display names |
| Claude subagents | always available (Agent tool) | — |

Record a CLI's real path in local-notes once found. A backend counts as
**available** only after it returned a one-word smoke reply this session
(`scripts/call_local.sh <base-url> <model> "Reply with exactly: OK" 512` for
local and cloud backends). Report the resulting roster in one line.

If a local engine isn't responding but its CLI exists, you may start it with
its documented command. **Sandbox guard:** in a cloud-hosted session,
`localhost` is not the owner's machine. If a server you started reports an
empty model list but the owner says models are installed, you started a fresh
instance in a sandbox: stop, say so, and don't pull models to "fix" it.

**A missing backend is a one-line ask, never a blocker.** Say what's missing
and how to enable it, then keep working with what is available.

## How to call each backend

### Local model engine and Ollama Cloud: `scripts/call_local.sh`

`scripts/call_local.sh <base-url> <model> <prompt> [max_tokens]` sends an
Anthropic-format request to `<base-url>/v1/messages` and falls back to
OpenAI-format `/v1/chat/completions` on a 404. It prints the reply on stdout
and a `[receipt]` line on stderr. Set `CALL_LOCAL_EFFORT` (`low`, `medium`,
`high`, ...) to send a reasoning effort; unset sends none. Keep the receipt.

Before the first local call in a session, read `references/local-backends.md`.

- The endpoint does not have to be this machine. Ask the owner for a remote
  URL; never scan the network for one. ⚠️ A non-localhost endpoint is **not
  private**: treat it like any cloud backend.
- Use at least a few hundred max_tokens; reasoning models spend hidden tokens
  first, and a small cap returns empty text.
- **Keep local calls to 1–2 at a time.** Local engines serialize or thrash
  under parallel load.
- **Ask a small local model for constrained plain text, not JSON schema.**
  Measured on one model and prompt: a one-word answer scored 12/12 on a real
  classification batch; native schema mode got 1 of 3 wrong, and a free-text
  schema field sent it into a 600-token repeat loop. For structured output,
  parse one-word replies yourself, or use `codex --output-schema` or
  `agy --json-schema`.
- **Embeddings are nearly free.** Use them to dedupe or cluster a batch before
  spending model calls on it.

A tag ending `:cloud` runs on Ollama's hardware and bills per token; the
daemon marks it with `remote_host`, and the resolver puts it in `cloud`, never
`local`. Before the first cloud call in a session, read
`references/backend-calls.md` for the command, prices, off-peak window and the
agentic `codex exec` profile route.

### OpenCode Zen

Use it when no local model fits and the work is not sensitive. Read
`references/backend-calls.md` before the first call in a session.

### Codex CLI

Read `references/codex.md` before routing work here: the model roles and the
slug filling each today, two cost traps that reverse the obvious choice, and
the CLI surface.

```bash
codex exec -m <MODEL> -s read-only --skip-git-repo-check -o <out.md> "task"
```

- **Choosing the model is your call, made by role** (everyday, small bounded
  job, hard problem, review), not a quota question for the owner. Slugs drift:
  run `scripts/codex_models.sh --list` and route only to a slug it prints.
- **Get the ID exactly right.** A wrong ID returns `400 … not supported with a
  ChatGPT account`, which reads like "no access" but means "no such model".
- **`codex review` is purpose-built for reviews.** Its syntax is in
  `references/codex.md` §3.
- **`--output-schema <FILE>`** gives schema-validated JSON for batch work.
- **`--oss --local-provider <ENGINE>`** runs Codex's agent loop on a local
  model at no API cost.
- **Keep `-s read-only` for questions and reviews.** The default can edit files
  without asking.

### Antigravity (`agy`)

Reaches Gemini and GPT-OSS 120B, plus Claude on a separate meter. Run
`agy models` for what it offers today; don't trust a remembered list. It
injects a large system prompt (about 27k input tokens for a one-line request),
so weigh it against a local model for big batches. Read
`references/backend-calls.md` before the first call, and
`references/cross-agent.md` for flags beyond the basic call.

### MCP bridges

`codex mcp-server` makes Codex an MCP server over stdio, so Claude Code can
call it as a tool instead of scraping stdout. Register it with the **absolute
path to the real executable**, not a `.cmd` shim. Recipe in
`references/cross-agent.md`. A call through a bridge spends the *callee's*
meter; say which meter you are spending.

### Running Claude Code on local weights

Running Claude Code itself on local weights via `ANTHROPIC_BASE_URL` did not
work (two attempts never finished in 5 minutes). Calling local models with the
script is the supported path. Read `references/routing-lessons.md` before
trying it again.

## What counts as grunt work

Log and JSON triage, file summary sweeps, test-data generation, format
conversion, classification and tagging, first-draft docstrings, commit-message
drafts, bulk rename plans, TODO extraction: high volume, low stakes, and
mechanically checkable. Route it to the cheapest backend that passes review.

**Consider routing the routing.** Sorting items into "needs judgment" and
"mechanical" is classification, which small local models do well. Review the
split before acting on it.

**Never route without review:** architecture decisions, security-sensitive
code, anything that ships unreviewed, final audit verdicts, judgment calls the
owner will rely on.

## Discipline

- **Receipts.** Every claim that a backend did work has a receipt behind it.
- **Report plain English, result first.** What happened, then the roster and
  the ledger totals.
- **Clean up only what you started.** Stop servers you launched if the owner
  won't need them; leave anything already running alone.
- **Missing pieces are one-line asks, not blockers.**
