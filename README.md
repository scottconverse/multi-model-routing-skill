# CLAUDE Model Routing 1024

**[Website](https://scottconverse.github.io/multi-model-routing-skill/) ·
[Manual](./docs/MANUAL.md) · [SKILL.md](./SKILL.md) ·
[Changelog](./CHANGELOG.md)**

**Version: v1.0.0**

`claude-model-routing-1024` is a skill for [Claude Code](https://claude.com/claude-code).
It is Claude Code-specific. Claude Code is the host. It decides, for each step,
whether to do the work itself, hand it to a Claude subagent at a chosen model
and effort, or send it off the Claude meter. Other harnesses (Codex,
Antigravity, DeepSeek Harness) will get their own skills. This one does not
install into them.

The backends it can reach, cheapest meter first:

1. **Local model engine**: Ollama or LM Studio on this machine. Free and private.
2. **OpenCode Zen**: free cloud models, no key, no account.
3. **Ollama Cloud**: `:cloud` models behind the local Ollama daemon, billed per token.
4. **Claude subagents**: on your Claude subscription, at a named model and effort.
5. **Codex CLI**: your ChatGPT quota, and the usual second lineage for an audit.
6. **Antigravity** (`agy`): Gemini, GPT-OSS 120B, and Claude on a separate meter.
   `agy models` lists what it has today.

Grunt work (log triage, bulk tagging, format conversion, first-draft
docstrings, test-data generation, TODO sweeps) goes to the cheapest backend
that passes review. Planning, judgment and final review stay on the top Claude
model. Output from a cheaper backend never ships unreviewed. The full rule and
the per-backend calls are in [`SKILL.md`](./SKILL.md).

**Five tiers. They are vocabulary, not backends.** Each names an intent: how
much capability a step needs and whose meter it may spend. The resolver
answers each one with this machine's real backend, model, effort and endpoint.

| Tier | Intent | Default | Meter |
|---|---|---|---|
| `planner` | plan, judge, audit, hard problems | Opus 5.5, effort high | Claude subscription |
| `implementer` | everyday implementation | Sonnet 5.5, effort medium | Claude subscription |
| `worker` | bounded coding and mechanical work | Haiku 5.5, effort xhigh for code | Claude subscription |
| `cloud` | metered, somebody else's metal | an Ollama Cloud `:cloud` model | Ollama credit, per token |
| `local` | free, private, this machine | what the local engine serves | nothing |

The Claude defaults come from the owner's repository benchmark of 2026-10-24
(4 tickets, strict acceptance). Model and effort are one choice: the same model
at a different effort is a different worker with a different cost. Each default
and its evidence is in
[`references/tier-preferences.json`](./references/tier-preferences.json). Ask the
resolver instead of guessing:

```bash
python3 scripts/tier_resolve.py --tier all --json --no-smoke
```

That command reads each source's own listing and spends nothing. A tier this
machine cannot resolve is refused by name, with the fix. It never falls back to
a default, because a silent fallback would spend a different meter and still
look like success. OpenCode Zen and Antigravity are reachable but in no tier:
name them when only they fit.

**Rank by cost per accepted item.** A cheap worker that fails review twice
costs three calls. The skill keeps a receipt ledger, one JSON line per routed
item in `routing-ledger.jsonl`, with the model, effort, tokens, retries,
review passes and whether the item was accepted. A claim that a backend did
work needs a receipt.

**Escalate by diagnosis.** When output fails review, name the failure. Too
shallow: same model, one effort step up. Beyond the model: the next model up.
Context too big or lost: split the task or hand off with a packet. The packet
holds the task, what was tried, the failing evidence and the files touched.

**A second model audits only a named risk.** Codex is the usual second
lineage. An audit with no named risk is spend without a question.

Only local engines keep data on your machine. Everything else is somebody's
cloud, Claude included. So the skill picks on cost and tells you to keep
genuinely sensitive material local.

## The cloud tier is the same daemon, metered

Ollama serves two kinds of model from one address, and the difference is in the
tag, not the URL. A plain tag is local and free. A `:cloud` tag runs on
Ollama's hardware and bills your Ollama credit per token. Ollama listens on
`http://127.0.0.1:11434`. The resolver tries `127.0.0.1` first, then `[::1]`,
and accepts an address only if its reply identifies Ollama. Another server on
that port is rejected by name.

```bash
CALL_LOCAL_DIALECT=openai scripts/call_local.sh   http://127.0.0.1:11434 deepseek-v4.1-flash:cloud "your prompt" 1024
```

Which model that tier picks is an order, not a guess:
[`references/tier-preferences.json`](./references/tier-preferences.json) lists
the cloud models in order and every entry names its evidence, the dated coding
run in
[`docs/evidence/ollama-cloud-coding-2026-09-23.md`](./docs/evidence/ollama-cloud-coding-2026-09-23.md).
The installed copy is yours to edit. Re-measure before trusting an entry more
than a month old. The per-machine
[`references/local-excludes`](./references/local-excludes.example) list filters
only the daemon's local half, so no pattern in it excludes a `:cloud` model.

## Why the "never unreviewed" rule is load-bearing

Same 7B local model, same machine, same day:

| Job | Result | Cost | Time |
|---|---|---|---|
| Classify 12 log files (known answers) | **12/12 correct** | $0 | 27 s |
| Adversarial review of a bash script | **~1 of 10 findings real** | $0 | 72 s |

Exact on mechanical work, inventive on judgment. That gap is the whole reason
the ladder exists — a small local model isn't "worse AI" you tolerate to save
money, it's a tool with one sharp edge and one blunt one.

## Claude Code can call other agents

MCP is the bus. `codex mcp-server` makes Codex an MCP server over stdio, so
Claude Code can call it as a native tool instead of scraping stdout. Register
it with the absolute path to the real executable, not a `.cmd` shim. A call
through a bridge spends the callee's meter, so say which meter you are
spending. See [`references/cross-agent.md`](./references/cross-agent.md).

## Install

This skill is for Claude Code only. Other harnesses get their own skills. The
installer copies the skill into Claude Code's skills directory and creates your
notes file from the template. It never overwrites a notes file that exists.

```bash
git clone https://github.com/scottconverse/multi-model-routing-skill.git
cd multi-model-routing-skill
python install.py                 # into ~/.claude/skills/claude-model-routing-1024
python install.py --project DIR   # into DIR/.claude/skills for one project
python install.py --list          # preview, change nothing
```

If an old `multi-model-routing` folder is in the same skills directory, the
installer tells you to remove it by hand. It does not delete it.

Your notes file, `references/local-notes.md`, holds one machine's facts:
hardware, CLI paths, quota. It is git-ignored on purpose, so `git status`
stays clean and no stray commit can publish it. To use the skill on a second
machine, install there too. Re-run `python install.py` to update.

## Uninstall

```bash
python install.py --uninstall          # add --list to preview
```

Your `local-notes.md` is preserved beside where the skill was, and the path is
printed — those are your measured machine facts, not disposable. Repeat
uninstalls get numbered backups; an existing one is never overwritten.

**It refuses to delete a git checkout.** If you installed by cloning, the
install *is* your working copy, and removing it would take your repository
history with it. Uninstall stops and says so. It also refuses any directory
without a `SKILL.md`, so a mistyped `--project` can't destroy something else.

Every install ships its own `install.py`, so you can uninstall from the install
itself. Any MCP servers you registered live in the agent's own config and are
unaffected.

## Model choice is looked up, not guessed

```bash
scripts/benchmarks.sh --open        # best open-weights models
scripts/benchmarks.sh --measure coding
scripts/benchmarks.sh --model deepseek --limit 10
```

`--help` lists every flag; `references/benchmarks.md` has the full table.

Rankings come from [Epoch AI's Benchmarking Hub](https://epoch.ai/benchmarks) —
a non-profit publishing under **CC-BY 4.0**, no account and no API key. The
script caches and **refetches when the data is over a week old**, so the skill
never carries rankings that rot.

It scores open-weights models on the same scale as proprietary ones, which is
the comparison a routing skill needs. ⚠️ But **open weights means downloadable,
not runnable** — the top open model is 2.8T parameters and needs 8× H200. Check
size against free RAM before treating a high score as a local option.

## Large prompts

`scripts/call_local.sh` takes the prompt three ways — a literal argument, `-`
for stdin, or `file:PATH`:

```bash
cat big.log | scripts/call_local.sh http://127.0.0.1:11434 qwen2.5:7b - 2048
```

`CALL_LOCAL_DIALECT=auto|anthropic|openai` picks the API dialect. `auto` probes
Anthropic then falls back — right for a local server, wrong for a gateway where
the dialect depends on the model, so state it when you know.

Use `-` or `file:` for real inputs. A literal prompt must fit in the OS
argument limit, and a batch input won't: it fails loudly (`Argument list too
long`, or `The command line is too long.` through a `.cmd` shim) rather than
truncating. The sigil is `file:` and not `@` because Git Bash on Windows
expands a leading `@` as a response file, silently splitting the file's
contents into separate arguments.

## "Local" doesn't have to mean this machine

`scripts/call_local.sh` takes a base URL and has no localhost assumption, so
any compatible local-engine endpoint works — including a beefier box on the
LAN serving a model that won't fit in your RAM. Ask the user for a remote URL;
do not scan the network for one.

⚠️ A remote endpoint is **not private**. The privacy property comes from
`localhost`, not from the word "local" - treat any non-localhost URL like a
third-party cloud backend.

## What's in here

```
SKILL.md                    the skill itself — read this first
scripts/call_local.sh       calls a compatible local-engine endpoint, with
                             Anthropic/OpenAI dialect fallback and a stderr
                             "receipt" line for evidence
scripts/tier_resolve.py     answers what each of the five tiers resolves TO on
                             this machine, from each source's own listing, with
                             no probe and no spend. WorkflowWright's scaffolder
                             calls it too, so a spec's tier and a live session
                             get the same answer
scripts/codex_models.sh     Codex's own model cache, read without hand-parsing
                             JSON — `--list` for slugs, `--model` for detail
scripts/benchmarks.sh       Epoch AI's open benchmark data (CC-BY, no key),
                             refetched when over a week old, so rankings cannot
                             rot in prose
references/codex.md         Codex: model selection BY CAPABILITY (not by
                             asking the user), the full CLI surface, and two
                             cost traps that reverse the obvious choice
references/cross-agent.md   how Claude Code, Codex and Antigravity find each
                             other and each other's models; the MCP bridges,
                             all verified end to end
references/benchmarks.md   grounding tier assignments in benchmark data, and
                             how to QUERY it rather than recall it
references/local-backends.md  local endpoint requirements, model inventory,
                             capability checks, and RAM limits
references/local-notes.example.md
                            template for machine/account-specific facts
                             (quota, CLI paths), kept OUT of SKILL.md so the
                             skill stays portable. Copy it to
                             references/local-notes.md and edit that copy —
                             which is git-ignored and never committed
references/local-excludes.example
                            the same rule for the local tier's model list: one
                             glob per line, naming ids this machine must not
                             load from a general-purpose local tier (another
                             harness's private profiles, models carrying their
                             own context settings). The installed copy is
                             references/local-excludes, git-ignored and never
                             committed; the template ships with every line
                             commented out, so it excludes nothing until you
                             edit yours
references/tier-preferences.json
                            per tier, an ORDERED list of preferred model
                             names, each with the source and date that put it
                             there. Discovery still decides what EXISTS; this
                             file only orders what exists, and a name it
                             prefers but the machine lacks is skipped rather
                             than invented. Edit it freely — it is yours to
                             disagree with
tests/test_call_local.py    offline smoke test for call_local.sh (spins up
                             mock HTTP servers; no real local engine needed) —
                             run with `python3 tests/test_call_local.py`
tests/test_docs_truth.py    checks this repo's own prose: one version agreed by
                             every file that states one, a skill description
                             inside the platform's cap, every script SKILL.md
                             names actually shipped, and every model id in prose
                             backed by a committed capture or a stated reason —
                             run with `python3 tests/test_docs_truth.py`
tests/fixtures/             committed captures of the listings the prose cites
                             (agy models, Codex's cache, the Ollama daemon, LM
                             Studio, OpenCode Zen), so a model name in these
                             docs can be checked with no daemon and no network
docs/MANUAL.md              the user manual — install, routing rule, every
                             backend, troubleshooting, honest limits, FAQ
docs/evidence/              the dated measurements the shipped preferences and
                             price estimates are sourced from
docs/index.html             the landing page, published via GitHub Pages
CHANGELOG.md                what changed, and why
install.py                  installs the skill into Claude Code (personal
                             or --project); --list for a dry run
CONTRIBUTING.md             the evidence rule: claims are backed by a run
docs/DISCUSSIONS_SEED.md    six open questions from building this
```

Run the suites from the repository root, for example
`python -X utf8 tests/test_docs_truth.py` and `python -X utf8 tests/test_install.py`.

## Requirements

`bash`, `curl`, `python3` (stdlib only, no pip installs) for the bundled
script. The skill itself works with whatever local engine and cloud backends
are actually available — nothing here requires a particular local engine.

## License

MIT — see [LICENSE](./LICENSE).
