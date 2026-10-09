---
name: multi-model-routing
description: >-
  Use this skill any time a request repeats one operation across many items:
  summarizing all the logs or documents in a folder, reformatting every file
  in a directory, tagging or classifying hundreds of rows, reviews, or
  records, sweeping a codebase for TODOs, or generating dozens-to-hundreds of
  test records. Phrases like "every file", "all of them", a folder path, or a
  count ("30 logs", "200 reviews") are the signal -- this is the required way
  to execute batch work, not an optional optimization, so invoke it before
  reading any files or writing any code. Also use it whenever another model
  or agent system enters the picture: a local model engine, OpenCode Zen,
  Antigravity, Codex/GPT, Gemini, or any non-Claude model -- reaching a model
  your own harness does not offer, offloading work to save Claude quota, or
  asking what model backends this machine has. Do not use for single-item
  analysis, architecture or design, security review, or prose writing.
---

# Multi-Model Routing

You have up to five routing tiers, on four separate meters. Use them
deliberately so the owner's Claude usage goes to work that actually needs
Claude:

1. **Local model engine** — free, private, no quota. Choose the engine with
   the largest usable local model inventory; see the selection rule below.
2. **OpenCode Zen** (cloud) — **free, no API key, no account.** 61 models
   advertised, 8+ of them free-tier. Costs nothing on any meter, which is why
   it sits above Codex.
3. **Codex CLI** — OpenAI models, billed to the owner's ChatGPT account.
   Also runs its agent loop on *local* models for free (`--oss`).
4. **Antigravity** (`agy`) — reaches multiple Gemini tiers, Claude on a
   separate meter, and free GPT-OSS 120B. `agy models` is live and
   authoritative; don't trust a remembered list, including this one — see
   `references/cross-agent.md` for current tiers and which job wants which.
5. **Claude subagents** (Agent tool) — billed to the owner's Claude usage.

**No single system reaches every model.** Antigravity is the only route to
Gemini and GPT-OSS, and a second, separately-billed path to Claude models.
Codex is the only route to the GPT-5.x fleet. Routing *across* systems is how
you reach a model your own harness doesn't offer. Check
references/cross-agent.md before concluding a model is unavailable: another system may reach it.

## Files in this skill and when to read them

- `references/local-notes.md`: read at the start of every run, before probing or routing anything.
- `references/local-notes.example.md`: read only when `references/local-notes.md` does not exist (fresh clone), to copy it into place.
- `references/discovery-and-model-choice.md`: read when `references/local-notes.md` does not exist (fresh-clone setup), and before picking a model to pull when no installed model fits (rough fit guide).
- `references/local-backends.md`: read before the first local engine call in a session, and before choosing a local model size against RAM.
- `references/backend-calls.md`: read before the first OpenCode Zen or Antigravity (`agy`) call in a session, for the exact commands, flags and measured numbers.
- `references/codex.md`: read before routing any work to Codex (model IDs, `codex review` syntax, `exec` flags).
- `references/cross-agent.md`: read before concluding a model is unavailable, before using `agy` flags beyond the basic call, and before registering an MCP bridge between agents.
- `references/benchmarks.md`: read before quoting or comparing any benchmark number, or when you need a measure, flag or CC-BY attribution text beyond the commands shown here.
- `references/routing-lessons.md`: read only before trying to run Claude Code itself on local weights via `ANTHROPIC_BASE_URL`.
- `scripts/call_local.sh`: run for every compatible local engine or OpenCode Zen call, including the one-word smoke test.
- `scripts/benchmarks.sh`: run before any tier assignment or model ranking claim, instead of recalling a ranking.
- `scripts/codex_models.sh`: run with `--list` before trusting a Codex model slug you have not used recently.

## Before anything else: read the local notes

Read `references/local-notes.md` in this skill folder. It holds
machine/account-specific facts (which Codex model has quota, where CLIs live)
that deliberately do NOT belong in this generic file. Every entry carries an
as-of date — treat anything more than a month old as a hypothesis to verify,
not a fact.

If `references/local-notes.md` does not exist, read `references/discovery-and-model-choice.md` for fresh-clone setup of that file.

## Routing rule

Two axes, cost and privacy. **Cost is the one that decides most calls.**

- **Cost, cheapest meter first:**
  1. **Local** — free and private. Grunt work starts with the local engine
     that exposes the largest usable model inventory.
  2. **OpenCode Zen** — free, no key. When no local model fits, this costs
     nothing, so it comes before anything metered. Its free tier includes
     models that outscore paid tiers further down this list.
  3. **Codex** — spends ChatGPT quota, roughly 10k+ tokens even for a trivial
     prompt. Real money; don't loop it carelessly.
  4. **Antigravity** — a separate meter again, and the only route to Gemini
     and GPT-OSS.
  5. **Claude Haiku** for bulk work that must stay on Claude; **premium
     Claude** (yourself, Opus-class subagents) reserved for core reasoning,
     architecture, security-sensitive work, and final review.

- **Privacy — state it honestly.** Only local engines keep data on the
  machine. **Everything else is somebody's cloud, including Claude itself**:
  this conversation already goes to Anthropic, Codex goes to OpenAI,
  Antigravity to Google, Zen to OpenCode and its upstream provider. A rule
  phrased as "never send to a third-party cloud" would forbid the harness you
  are running in, so don't pretend to follow one.

  The real distinction is **account-bound versus anonymous**. Codex,
  Antigravity and Claude run under the owner's own accounts, with terms and a
  relationship attached. Zen's free tier is anonymous — no key, no account, no
  data-handling commitment tied to him, and no controllable quota.

  So: for genuinely sensitive material — secrets, credentials, private client
  code, anything he has said not to share — use **local models only**, and ask
  first if you are unsure. For ordinary work, all of these are already in play
  every day; pick on cost.

- **Open source first.** Where an open-weights model can do the job, prefer it
  — over a paid API model, and when choosing what to pull. This is the owner's
  standing preference and it is not only about cost: open weights keep data on
  the machine when run locally, cost nothing per call, and cannot be deprecated
  out from under you. It is also no longer a capability sacrifice — on the open
  data (`scripts/benchmarks.sh --open`), leading open-weights models score
  *above* several paid tiers this skill routes to. Check before assuming the
  paid option is better.

  ⚠️ **"Open weights" means downloadable, not runnable.** Before treating a
  high-scoring open model as a local option, check its size against free RAM.
  The top open model on that list is 2.8T parameters and needs 8× H200 — it is
  an API option with better licensing, not something this machine will host.
  Three separate questions: is it good (the data), can I run it (size vs RAM,
  see `references/local-backends.md`), and can I reach it another way (API
  providers, or Antigravity's free `gpt-oss-120b`). A big open model reached
  over an API is **not private** — the privacy rule applies to it exactly as it
  does to Codex.

Local model output is raw material: it never ships unreviewed. You (or a
Claude subagent) review before it counts.

**Tier assignments are claims about capability — ground them.** Run
`scripts/benchmarks.sh` rather than recalling a ranking. It pulls Epoch AI's
open benchmark data (CC-BY, no account, no API key), refetches itself when the
cache is over a week old, and marks open-weights versus API-only, so local and
cloud sit on one scale:

```bash
scripts/benchmarks.sh --open              # best open-weights models
scripts/benchmarks.sh --measure coding    # code work specifically
scripts/benchmarks.sh --model deepseek    # one family
```

A measured result on this machine still outranks a leaderboard — use the data
to pick what to *try*, and a receipt to decide what to *keep*. **Never invent a
score:** the data is one curl away, so a number without a call behind it has no
excuse. Details, other measures, and the attribution CC-BY requires are in
`references/benchmarks.md`.

## Choose the local engine by model inventory

Do not assume or hard-code a particular local LLM engine. Discover the local
engines available on the machine using their live CLI, API, or other native
model-listing mechanism. Count the models that are reachable, fit the
hardware, and can satisfy the current task; then use the engine with the
largest usable local model inventory. After choosing the engine, select the
best task-fit model from that engine. If it cannot provide a suitable model,
fall back to the next-largest usable inventory.

Treat the inventory as session state: verify the engine and model list before
the first routed call, cache the result for the session, and do not rank
engines by brand, remembered defaults, or a stale notes file. If two engines
tie, prefer the one with the best task-fit model and the simplest healthy
call path.

## Discover lazily, prove before claiming

Probe a backend only when about to route work to it, and cache the result for the session; a full sweep costs time and spends quota.

| Backend | Probe | Healthy looks like |
|---|---|---|
| Each local engine | Its live model-list command or API | Reachable model list and capability metadata |
| OpenCode Zen | `GET https://opencode.ai/zen/v1/models` | JSON list, no key sent |
| Codex CLI | `codex doctor` | active model, auth mode, install health |
| Antigravity | `agy models` | model IDs + display names |
| Claude subagents | always available (Agent tool) | — |

`agy` is usually **not on PATH** — on Windows it's at
`%LOCALAPPDATA%\agy\bin\agy.exe`. Record the real path in local-notes.
`codex doctor` beats `--version` + `login status`: one call, and it reports the
configured model too.

A backend counts as **available** only after it has returned a one-word smoke
reply in this session (`scripts/call_local.sh <base-url> <model> "Reply with
exactly: OK" 512` for local backends). The probe and the smoke test are one
step, not two. Report the resulting roster to the user as a single line.

If a local engine isn't responding but its CLI exists, you may start it using
the engine's documented command. **Sandbox guard:** some sessions (e.g. a cloud-hosted
Cowork or Claude Code environment) run in a container where `localhost` is
not the user's actual machine. If you start a server and it reports an empty
model list but the user says they have models installed, you almost
certainly started a fresh instance inside a sandbox that isn't their real
machine — stop, tell the user, and do not pull models to "fix" it. If you're
unsure whether this session runs locally or in a cloud sandbox, say so rather
than assuming.

**A missing backend is a one-line ask, never a blocker.** Say what's missing
and how to enable it ("Codex CLI isn't installed — install the Codex app or
`npm i -g @openai/codex` and log in, and I'll use it next time"), then keep
working with whatever IS available.

## How to call each backend

### Local model engine — use the bundled script when compatible

`scripts/call_local.sh <base-url> <model> <prompt> [max_tokens]` sends an
Anthropic-format request to `<base-url>/v1/messages` and automatically falls
back to OpenAI-format `/v1/chat/completions` if that 404s (older builds).
It prints the reply on stdout and a `[receipt]` token-usage line on stderr —
keep that receipt; it backs any claim that the backend did work.

Before the first local engine call in a session, read
`references/local-backends.md` for local endpoint requirements, selection
guidance, model capability checks, and RAM rules. Two things
worth knowing up front — **tool support is a property of the model, not the
server** (a coder-tuned model may have no tool training at all), and
**embeddings are nearly free** and excellent for deduping or clustering a batch
before you spend model calls on it.

- The endpoint does not have to be this machine. `call_local.sh` takes a base
  URL, so use the selected engine's compatible endpoint and model identifier.
  Ask the user for a remote URL; do not scan the network for one. ⚠️ A remote
  endpoint is **not private**: the privacy guarantee comes from `localhost`,
  not from the word "local." Treat a non-localhost URL exactly like a
  third-party cloud backend and get an explicit OK before sending anything
  sensitive.
- Use at least a few hundred max_tokens; reasoning models spend hidden tokens first and a small cap returns empty text.
- **Concurrency: keep local calls to 1–2 at a time.** Local engines serialize
  or thrash under parallel load, especially when requests force model swaps.
- **Ask a small local model for constrained plain text, NOT JSON schema.**
  Measured on the same model and prompt: a one-word answer scored **12/12** on
  a real classification batch, while a native schema mode got **1 of 3 wrong**,
  and adding a free-text string field to the schema made it
  degenerate into a 600-token repeat loop. Schema-forcing costs accuracy at
  this size. Want structured output? Either parse the one-word replies
  yourself, or route to a tier that handles schemas well — `agy
  --json-schema` or `codex --output-schema`.

### OpenCode Zen: free cloud, no key, no account

Use it when no local model fits and the work is not sensitive. Before the first OpenCode Zen call in a session, read `references/backend-calls.md` (exact command, dialect setting, verified numbers).

### Codex CLI

Before routing work to Codex, read `references/codex.md`.

```bash
codex exec -m <MODEL> -s read-only --skip-git-repo-check "task"
```

- **Capability decides which models CAN do the task; among the capable models,
  quota and cost decide which one to use.** The choice is yours, not a question
  for the user. These models have distinct, published strengths:
  bulk grunt work → `gpt-5.6-luna` (or `gpt-5.4-mini` when the batch has images
  or long inputs); fast interactive code edits → `gpt-5.3-codex-spark`; review,
  audits and long agentic runs → `gpt-5.6-sol`. Ask the user only if a call
  actually fails on quota. **These slugs are prose, not a live source — they
  will drift.** `scripts/codex_models.sh --list` reads Codex's own model
  cache; check it before trusting a slug you have not used recently.
- **Get the ID exactly right.** A wrong model ID returns `400 … not supported
  with a ChatGPT account`, which reads like "no access" but means "no such
  model." Don't generalize one rejection into "that tier is unavailable."
- **`codex review` is purpose-built for reviews** — prefer it over hand-rolling a review prompt through `exec`.
- **`--output-schema <FILE>`** gives schema-validated JSON instead of prose to
  parse. Use it for batch work.
- **`--oss --local-provider <ENGINE>`** runs Codex's own agent loop against a
  local model — Codex's tooling and sandboxing at zero API cost. Query the
  installed CLI's live help for supported provider values, then pass the
  engine selected by the model-inventory rule above.
- **Keep `-s read-only` for questions and reviews.** The default is
  workspace-write with approval=never — it WILL edit files without asking.
- Multi-turn: `codex exec resume --last "follow-up"`.

### Antigravity (`agy`)

Reaches Gemini and GPT-OSS 120B, plus Claude Sonnet/Opus 4.6 on a separate meter. It injects a large system prompt (about 27k input tokens even for a one-line request), so weigh it against a local model for very large batches. Before the first `agy` call in a session, read `references/backend-calls.md` (commands, structured-output flags, `agy models`); for flags beyond those, read `references/cross-agent.md`.

### Agents driving agents (MCP)

Before registering an MCP bridge, read `references/cross-agent.md`.

`codex mcp-server` makes Codex an MCP server over stdio, so any MCP client —
Claude Code, Cowork, Antigravity — can call Codex as a native tool instead of
shelling out and scraping stdout. It exposes `codex` (run a session) and
`codex-reply` (continue a thread).

Register it in the client's MCP config with the **absolute path to the real
executable**, not a PATH shim — `.cmd` wrappers commonly fail to spawn under
stdio MCP. Recipe and a verified end-to-end run are in
`references/cross-agent.md`.

**A call through a bridge spends the *callee's* quota.** Routing Antigravity →
Codex bills Codex, not Antigravity. That's useful when one meter is tight —
but be deliberate, and say which meter you're spending.

### Claude subagents

Pass `model: "haiku" | "sonnet" | "opus" | "fable"` on the Agent call — the
tool's own enum is the live source of truth here, and it already updates every
session on its own; nothing in this skill needs to track it separately.
Mechanical bulk work that must stay on Claude goes to Haiku. Cap every
fan-out, track your agents, never fire-and-forget.

**Delegate WHAT, never HOW.** Give a subagent the outcome and let it choose the
route. Don't hand it the URL to fetch, the search query to run, or a numbered
procedure — that spends your tokens writing instructions the agent could
derive, and it caps the result at your guess rather than its investigation. A
brief should be self-contained and state the goal, the constraints, and what
"done" looks like. If you find yourself writing step 3, you're doing the work
twice.

**Consider routing the routing.** Deciding *where* work goes is classification,
and classification is exactly what small local models do well — a 7B scored
12/12 on the batch benchmark in `references/local-backends.md`. On a long
sweep, having a local model pre-sort items by "needs judgment / mechanical"
costs nothing and keeps premium tokens for the work itself rather than the
dispatch. Review its split before acting on it, same as any local output.

**You drive local models constantly — that's this whole skill.** Use
`scripts/call_local.sh`. It works, it's fast, and it produces receipts.

Running Claude Code itself on local weights via `ANTHROPIC_BASE_URL` does not work (two attempts never finished in 5 minutes); calling local models is the supported path. Before trying that path, read `references/routing-lessons.md`.

## Choose the best local model from the selected engine

1. **Compare engines first:** choose the local engine with the largest usable
   model inventory, as described above.
2. **Inventory that engine:** prefer an installed model that fits — zero
   download.
3. **If nothing installed fits** (vision, stronger coding, longer context):
   pick the best current open model for the job. **Look up model rankings (scripts/benchmarks.sh first) instead of recalling them, because the field moves monthly.** Artificial Analysis scores open-weights models on the
   same indices as proprietary ones, so a local model and the cloud model you'd
   otherwise use are directly comparable. Query it via the OpenRouter MCP
   (`list-benchmarks source=artificial-analysis`, or `list-models` with
   `sort=coding-high-to-low` / `min_coding_index=`); the web page is
   JavaScript-rendered and a plain fetch returns no numbers. Method, caveats
   and rules in `references/benchmarks.md`.
   Before picking which model to pull, read the rough fit guide in `references/discovery-and-model-choice.md`.
4. **Respect the hardware:** check available RAM/VRAM before choosing a size.
   A model that barely fits will thrash; prefer a quantization with headroom.
5. **Confirm before big downloads:** a multi-GB pull writes to the user's
   disk — say what, from where, how big, and get an OK. Small pulls on an
   already-approved plan can proceed.
6. **Smoke-test after loading** before routing real work at it.

## What counts as grunt work (route local-first)

Log/JSON triage, file summarization sweeps, test-data generation, format
conversion, classification/tagging, first-draft docstrings, commit-message
drafts, bulk renaming plans, extracting TODOs — anything high-volume,
low-stakes, and mechanically checkable.

**Never route to local models or Codex without review:** architecture
decisions, security-sensitive code, anything that ships unreviewed, final
audit verdicts, judgment calls the owner will rely on.

## Discipline

- **Escalate instead of looping.** If a backend's output fails your review
  twice on the same piece of work, escalate one tier (local → Codex or Haiku
  → premium Claude). Do not burn a third attempt at the same tier.
- **Receipts.** Any claim that a backend did work is backed by evidence of
  the actual call — reply text or the `[receipt]` usage line.
- **Report plain-English, TL;DR first.** What happened, then the roster.
- **Clean up only what you started.** Stop servers/processes you launched if
  the user won't need them; leave anything that was already running alone.
- **Missing pieces are one-line asks, not blockers.**
