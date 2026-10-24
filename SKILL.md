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

You have **four routing tiers**, on four separate meters. A tier names an
*intent* — how much capability a step needs and whose meter the call may spend —
and the resolver on this machine answers it with a concrete backend, model and
endpoint. Tiers are the vocabulary; the resolver is the discovery mechanism.

| Tier | Intent | Typical answer | Meter |
|---|---|---|---|
| `planner` | plan, coordinate, audit, push | a frontier subscription model (Claude Fable/Opus; the top OpenAI model via Codex) | your Claude or ChatGPT subscription |
| `worker` | coding and mechanical work | a mid-tier subscription model (Claude Sonnet/Haiku; Sol/Luna via Codex) | the same subscription |
| `cloud` | metered, somebody else's metal | an **Ollama Cloud** model behind the daemon at `http://[::1]:11434` | **your Ollama credit, billed per token** |
| `local` | free, private, this machine | whatever the local engine is serving | nothing |

**Never guess a tier's answer — ask.** One command, no network, no token spend:

```bash
python3 scripts/tier_resolve.py --tier all --json --no-smoke
```

It reads each source's own listing — the CLI's `--help`, the daemon's model
list — and sends no probe to any model, so it costs nothing and answers in a
second. A tier this machine cannot resolve is **refused by name, with the fix**,
and it never falls back to a default: a silent fall spends a different meter and
reports a run that looks like success. WorkflowWright's scaffolder calls this
same script when a spec names a `tier`, so a live session and a generated
workflow answer a tier the same way.

**Two backends are reachable and in no tier, by decision.** OpenCode Zen (free,
no key, no account) and Antigravity (`agy` — Gemini, GPT-OSS 120B, and Claude on
a separate meter) are reached by naming them explicitly: their URL, or their
CLI. Neither is this machine's local engine and neither fits the
capability-versus-location split the four tiers are built on, so neither is a
tier. That is a statement about vocabulary, not about reach — a request only
Antigravity or Zen can serve is still reachable, and `agy models` (live) and
Zen's `/v1/models` are still the sources for what they offer.

**No single system reaches every model.** Antigravity is the only route to
Gemini and GPT-OSS, and a second, separately-billed path to Claude models.
Codex is the only route to the GPT-5 family. Routing *across* systems is how
you reach a model your own harness doesn't offer — read
`references/cross-agent.md` before assuming a model is unavailable.

**The model backends this skill reaches, cheapest meter first.** The first two
are free, the third is metered, and the rest spend a subscription:

1. **Local model engine** — free and private: whichever engine on this machine
   exposes the largest usable model inventory, called with
   `scripts/call_local.sh`.
2. **OpenCode Zen** — free cloud models, no key and no account; in no tier, so
   name it. Reach it with the same script and `CALL_LOCAL_DIALECT=openai`.
3. **Ollama Cloud** — the `cloud` tier: `:cloud` models behind the daemon at
   `http://[::1]:11434`, billed per token to your Ollama credit.
4. **Codex CLI** — your ChatGPT quota. `references/codex.md` picks the model by
   capability, and `scripts/codex_models.sh --list` says which slugs exist.
5. **Antigravity** (`agy`) — also in no tier: Gemini, GPT-OSS 120B, and Claude
   on a meter of its own. `agy models` lists what it has.
6. **Claude subagents** — the Agent tool's own `model:` enum, for bulk work that
   must stay on Claude.

## Before anything else: read the local notes

Read `references/local-notes.md` in this skill folder. It holds
machine/account-specific facts (which Codex model has quota, where CLIs live)
that deliberately do NOT belong in this generic file. Every entry carries an
as-of date — treat anything more than a month old as a hypothesis to verify,
not a fact.

That file is git-ignored — it describes one machine, so it stays out of
version control. On a fresh clone it won't exist yet: copy
`references/local-notes.example.md` to `references/local-notes.md` and fill it
in as you learn things. If it's missing, say so and carry on; it is not a
blocker.

Two more files beside it are yours, git-ignored for the same reason, and read
by `scripts/tier_resolve.py` when it resolves a tier:

- `references/local-excludes` — glob patterns, one per line, for local model
  ids this machine must not load from a general-purpose tier (another
  harness's private profiles, ids carrying their own context settings). A
  matching id is rejected with the file and line that did it, never dropped
  silently. The template ships all-comment, so it excludes nothing until you
  write a pattern.
- `references/tier-preferences.json` — per tier, an ordered list of preferred
  model names with the source and date behind each. Discovery decides what
  exists; this only orders what exists, so a name your machine lacks is
  skipped rather than invented. No preferred name available means the resolver
  falls back to its own metadata rule and says so.

## Routing rule

Two axes, cost and privacy. **Cost is the one that decides most calls.**

- **Cost, cheapest meter first:**
  1. **`local`** — free and private, nothing on any meter. Grunt work starts
     with the local engine that exposes the largest usable model inventory.
  2. **OpenCode Zen, named explicitly** — free, no key, no account, and in no
     tier. When no local model fits, this costs nothing, so it comes before
     anything metered. Its free tier includes models that outscore paid
     options further down this list.
  3. **`cloud`** — an Ollama Cloud model behind the daemon at
     `http://[::1]:11434`. Somebody else's hardware, billed to your Ollama
     credit **per token**. Cheap is not free: check the price before a large
     batch, and never quote a dollar figure the report did not compute. The
     models this tier may pick are ordered in `references/tier-preferences.json`
     — the section below says where that order came from.
  4. **`worker`** — spends ChatGPT or Claude subscription quota. A trivial
     prompt is thousands of tokens; don't loop it carelessly.
  5. **`planner`** — the frontier subscription tier, reserved for core
     reasoning, architecture, security-sensitive work, final review, and push.
     Antigravity, when you name it explicitly, is a separate meter again and
     the only route to Gemini and GPT-OSS.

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

Do NOT run a discovery sweep just because this skill loaded. Probe a backend
the first time you're about to route real work at it, probe only the backends
you're considering, and cache the result for the rest of the session.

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

**Read `references/local-backends.md`** for local endpoint requirements,
selection guidance, model capability checks, and RAM rules. Two things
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
- Reasoning-style local models spend hidden "thinking" tokens before visible
  output — a small `max_tokens` can return empty text. Always give at least a
  few hundred; the script defaults to 1024.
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

### Ollama Cloud — the `cloud` tier, same daemon, metered

The Ollama daemon on this machine serves two kinds of model from one address,
and the difference is in the tag — not in the URL, the script, or the dialect:

- a plain tag (`qwen3.6:8b`) is the **`local`** tier: free, on this machine,
  `free-local` in the resolver's record;
- a tag ending `:cloud` (`deepseek-v4.1-flash:cloud`) is the **`cloud`** tier:
  Ollama runs it on its own hardware on the other side of the same API and
  bills **your Ollama credit, per token** — `ollama-credit` in the record.

The daemon's own listing is the discovery source: the entries carrying a
`remote_host` are the cloud tier, the ones without it are the local tier. Use
`http://[::1]:11434` — **not `127.0.0.1:11434`**, which is LM Studio's port on
this machine. `python3 scripts/tier_resolve.py --tier cloud --json` prints which
`:cloud` model this machine would pick and why.

```bash
CALL_LOCAL_DIALECT=openai scripts/call_local.sh \
  http://[::1]:11434 deepseek-v4.1-flash:cloud "your prompt" 1024
```

- **Metered, and off this machine.** The bytes are processed on Ollama's
  hardware, so every privacy rule that applies to Codex applies here, and the
  credit is a balance that runs down per token. A `:cloud` id appearing in
  `/api/tags` is not permission to run a 200-item batch on it.
- **The order this tier tries models in is a measurement, not a preference.**
  `references/tier-preferences.json` lists the cloud models in order, and every
  entry names the evidence: `docs/evidence/ollama-cloud-coding-2026-09-23.md`,
  where 15 Ollama Cloud models ran as coding agents against real open-source
  bugs and were graded by the projects' own tests. Re-measure before trusting an
  entry more than a month old, and edit the file — the installed copy is yours.
- **`references/local-excludes` does not apply here.** That per-machine list
  filters the daemon's *local* half (a matching id is rejected for the local
  tier, with the file and line that did it). A `:cloud` model is not on this
  machine to load, so no pattern in that file excludes one.
- **`--report` costs a run from a dated price table** and labels the figure
  `est.`. The real bill is Ollama's own usage page.

### OpenCode Zen — free cloud, same script

The bundled script reaches it too; it is an OpenAI-dialect endpoint, so state
the dialect rather than letting `auto` probe:

```bash
CALL_LOCAL_DIALECT=openai scripts/call_local.sh \
  https://opencode.ai/zen deepseek-v4-flash-free "your prompt" 1024
```

- **No API key and no account.** `GET /v1/models` lists them; the ones ending
  `-free` cost nothing. It printed **80** models on 2026-09-23, and that listing
  is committed as `tests/fixtures/opencode-zen-models.json` — read the capture
  for a name, and the endpoint for whether the name is still there. *Verified
  2026-08-09 from this machine:* a one-word reply in **9.1 s**,
  `[receipt] in=88 out=21`, no credentials sent.
- **State the dialect.** `auto` probes `/v1/messages` first and Zen serves that
  path only for paid Claude models, answering 401/400 for free ones — a 400 is
  usually a genuine bad request, so the fallback deliberately does not retry on
  it. `CALL_LOCAL_DIALECT=openai` skips the wrong guess entirely.
- **Use it when no local model fits and the work is not sensitive.** It is free,
  so it beats spending ChatGPT or Claude quota. On the open benchmark data
  `deepseek-v4-flash-free` scores above several paid models in the same table,
  which is the point — run `scripts/benchmarks.sh` and read the current rows
  rather than trusting a number recalled from prose. The measured table, with
  its source and date, is in `references/benchmarks.md`.
- **Anonymous means unaccountable.** No key means no terms tied to the owner
  and no controllable quota. Fine for ordinary work; for secrets, credentials
  or private client code, stay local.

### Codex CLI

```bash
codex exec -m <MODEL> -s read-only --skip-git-repo-check "task"
```

**Read `references/codex.md` before routing work here.** It holds the model
capability table, two cost traps that reverse the obvious choice, the
discovery rules, and the rest of the CLI surface.

- **Choosing the model is YOUR call, made on capability — not a quota question
  you put to the user.** These models have distinct, published strengths:
  bulk grunt work → `gpt-5.6-luna`; balanced one-shot work → `gpt-5.6-terra`;
  review, audits and long agentic runs → `gpt-5.6-sol`. Ask the user only if a
  call actually fails on quota. **These slugs are prose, not a live source —
  they will drift, and two rows that used to sit here are already gone** (a
  vision-capable mini and a latency-optimized model; `codex.md` §1 says what
  replaced them). `scripts/codex_models.sh --list` reads Codex's own model
  cache; run it — do not route to a slug from memory or from this list, and do
  not point a job needing images or a fast interactive loop at Codex until that
  command prints a model that offers it.
- **Get the ID exactly right.** A wrong model ID returns `400 … not supported
  with a ChatGPT account`, which reads like "no access" but means "no such
  model." Don't generalize one rejection into "that tier is unavailable."
- **`codex review` is purpose-built for reviews** — prefer it over hand-rolling
  a review prompt through `exec`.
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

```bash
agy -p "task" --model gemini-3.6-flash-low
agy -p "task" --model <M> --output-format json --json-schema schema.json
```

**The best structured-batch surface on this machine** — verified 2.1 s for a
schema-validated classification, with a token receipt in the same JSON.
`--json-schema` requires `--output-format json`, or it errors.

- `agy models` lists what's available — free, first-class, no equivalent in
  Codex. Use it instead of guessing; the committed record of what it printed on
  2026-09-23 is `tests/fixtures/agy-models-list.txt`.
- Reaches models nothing else here does: **Gemini** and **GPT-OSS 120B**, plus
  Claude Sonnet/Opus 4.6 on a **separate meter from Claude quota** — both still
  offered on 2026-09-23, and both listed by `agy models` rather than assumed.
- ⚠️ It injects a large system prompt — ~27k input tokens even for a one-line
  request. Fast and structured, but not cheap per item; for very large batches
  weigh it against a local model.
- Details and flags: `references/cross-agent.md`.

### Agents driving agents (MCP)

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

The one thing that does NOT work is *replacing your own inference backend* with
a local server — running Claude Code itself on local weights via
`ANTHROPIC_BASE_URL`, rather than calling out to them. That path is
protocol-compatible (compatible local servers accept every field Claude Code sends) but
impractical: a large system prompt costs ~42 s of prompt processing per call on
a small model, and Claude Code makes several calls per turn. Two attempts never
finished in 5 minutes. Calling local models = yes. Being one = no. Full
findings in `references/cross-agent.md`.

## Choose the best local model from the selected engine

1. **Compare engines first:** choose the local engine with the largest usable
   model inventory, as described above.
2. **Inventory that engine:** prefer an installed model that fits — zero
   download.
3. **If nothing installed fits** (vision, stronger coding, longer context):
   pick the best current open model for the job. **Check Artificial Analysis
   rather than reasoning from memory** — it scores open-weights models on the
   same indices as proprietary ones, so a local model and the cloud model you'd
   otherwise use are directly comparable. Query it via the OpenRouter MCP
   (`list-benchmarks source=artificial-analysis`, or `list-models` with
   `sort=coding-high-to-low` / `min_coding_index=`); the web page is
   JavaScript-rendered and a plain fetch returns no numbers. Method, caveats
   and rules in `references/benchmarks.md`.
4. **Respect the hardware:** check available RAM/VRAM before choosing a size.
   A model that barely fits will thrash; prefer a quantization with headroom.
5. **Confirm before big downloads:** a multi-GB pull writes to the user's
   disk — say what, from where, how big, and get an OK. Small pulls on an
   already-approved plan can proceed.
6. **Smoke-test after loading** before routing real work at it.

Rough fit guide (verify against current reality): general/summarization →
mid-size instruct model; code grunt work → a coder-tuned variant; vision → a
VL model; long-context sweeps → whatever holds the largest stable context on
this hardware.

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
