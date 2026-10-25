# multi-model-routing

**[Website](https://scottconverse.github.io/multi-model-routing-skill/) ·
[Manual](./docs/MANUAL.md) · [SKILL.md](./SKILL.md) ·
[Changelog](./CHANGELOG.md)**

**Version: v0.3.10**

**This skill now lives inside WorkflowWright**, at `routing/` in
[scottconverse/WorkflowWright](https://github.com/scottconverse/WorkflowWright):
one repository, two skills, one gate. Nothing about the skill changed with the move.
It is still complete on its own — its own `SKILL.md`, `references/`, `docs/`,
installer and tests — so every install below still works exactly as written, and a
clone of this directory is still a working copy of this skill. From a WorkflowWright
checkout there is one thing to know: `python3 install.py` at the repository root
installs *both* skills into every harness on the machine in one command, while
`python3 routing/install.py` still installs only this one.

A [Claude Code](https://claude.com/claude-code) / Claude Cowork / Antigravity
skill that routes batch and mechanical work across whatever model backends are
actually available on the machine — the local LLM engine with the largest
usable model inventory, Ollama Cloud (metered, per token, reached through the
same local daemon), OpenCode Zen (free cloud models, no API key), the Codex CLI
(OpenAI models), Antigravity (`agy`: Gemini, GPT-OSS 120B, and Claude 4.6 on a
separate meter — `agy models` lists what it has today), and Claude itself —
instead of defaulting everything to premium Claude usage.

Grunt work (log triage, bulk tagging, format conversion, first-draft
docstrings, test-data generation, TODO sweeps — anything high-volume and
mechanically checkable) is routed **cheapest meter first**: local, then
OpenCode Zen (free), then the metered cloud tier, then the worker tier on your
own subscription, with the planner tier reserved for architecture,
security-sensitive work, and final review. Local output never ships
unreviewed. Full routing rule, discovery protocol, and per-backend call
instructions are in [`SKILL.md`](./SKILL.md).

**Four tiers, and they are vocabulary, not backends.** `planner`, `worker`,
`cloud` and `local` each name an *intent* — how much capability a step needs
and whose meter the call may spend — and the resolver answers each one with
this machine's actual backend, model and endpoint:

```bash
python3 scripts/tier_resolve.py --tier all --json --no-smoke
```

That command reads each source's own listing and spends nothing. A tier this
machine cannot resolve is refused **by name**, with the fix, and never falls
back to a default — a silent fall would spend a different meter and report a
run that looks like success. OpenCode Zen and Antigravity are reachable and in
no tier: name them explicitly.

For local work, the **Local model engine** tier discovers the engines available
on the machine,
counts their reachable models, and uses the engine with the largest usable
local model inventory. It does not assume a particular engine or provider.

Only local engines keep data on your machine. Everything else is
somebody's cloud — including Claude — so the skill picks on **cost** and tells
you to keep genuinely sensitive material local rather than pretending a
"never use the cloud" rule it would violate on every call.

## The cloud tier is the same daemon, metered

Ollama serves two kinds of model from one address, and the difference is in the
tag, not the URL: a plain tag is local and free, and a `:cloud` tag runs on
Ollama's hardware and bills **your Ollama credit per token**. Reach it at
`http://[::1]:11434` — not `127.0.0.1:11434`, which is LM Studio's port here:

```bash
CALL_LOCAL_DIALECT=openai scripts/call_local.sh \
  http://[::1]:11434 deepseek-v4.1-flash:cloud "your prompt" 1024
```

Which model that tier picks is an **order, not a guess**:
[`references/tier-preferences.json`](./references/tier-preferences.json) lists
the cloud models in order and every entry names its evidence, the dated coding
run in
[`docs/evidence/ollama-cloud-coding-2026-09-23.md`](./docs/evidence/ollama-cloud-coding-2026-09-23.md).
The installed copy is yours to edit; re-measure before trusting an entry more
than a month old. The per-machine
[`references/local-excludes`](./references/local-excludes.example) list filters
only the daemon's *local* half, so no pattern in it excludes a `:cloud` model.

## Why the "never unreviewed" rule is load-bearing

Same 7B local model, same machine, same day:

| Job | Result | Cost | Time |
|---|---|---|---|
| Classify 12 log files (known answers) | **12/12 correct** | $0 | 27 s |
| Adversarial review of a bash script | **~1 of 10 findings real** | $0 | 72 s |

Exact on mechanical work, inventive on judgment. That gap is the whole reason
the ladder exists — a small local model isn't "worse AI" you tolerate to save
money, it's a tool with one sharp edge and one blunt one.

## Agents can drive each other

MCP is the common bus, and all three directions are verified on real hardware:
Claude Code → Codex, Antigravity → Codex, and Codex → Chrome DevTools. So a
Claude session can hand work to Codex as a native tool rather than shelling
out. **Registration is per-agent, not global** — each harness keeps its own
config. See [`references/cross-agent.md`](./references/cross-agent.md).

## Install

**Easiest — the installer.** It auto-detects Claude Code, Codex, Antigravity and
DeepSeek Harness, installs into each one that is here, and creates your notes
file from the template without ever overwriting an existing one:

```bash
git clone https://github.com/scottconverse/multi-model-routing-skill.git
cd multi-model-routing-skill
python3 install.py            # --list to preview, --app claude|codex|antigravity|dsh,
                              # --project DIR for one project, --skills-dir DIR for
                              # any other destination
```

### Or install by hand

Skills are auto-discovered from two locations:

- **Personal, all projects on this machine:** clone directly into
  `~/.claude/skills/multi-model-routing` (the folder name must match
  `multi-model-routing` — that's what `SKILL.md`'s `name:` field expects,
  independent of what this repo happens to be called on GitHub).

  ```bash
  git clone https://github.com/scottconverse/multi-model-routing-skill.git \
    ~/.claude/skills/multi-model-routing
  ```

- **One project only:** clone into that project's `.claude/skills/multi-model-routing`
  instead. Most people want the personal install above — it's what makes the
  skill "general," applying across every project you touch on that machine.

Then create your machine's notes file, which the skill reads on startup:

```bash
cp references/local-notes.example.md references/local-notes.md
```

That copy is git-ignored on purpose. It records your hardware, install paths
and quota state — facts about one machine that have no business in version
control — so `git status` stays clean and no stray commit can publish them.

To use it on a second machine, repeat the clone and the copy there. There's no
sync mechanism beyond git — `git pull` inside the installed folder picks up
updates, and your `local-notes.md` is untouched by it.

## Uninstall

```bash
python3 install.py --uninstall          # add --list to preview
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
cat big.log | scripts/call_local.sh http://localhost:11434 qwen2.5:7b - 2048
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
`localhost`, not from the word "local" — treat any non-localhost URL like a
third-party cloud backend.

## What's in here

```
SKILL.md                    the skill itself — read this first
scripts/call_local.sh       calls a compatible local-engine endpoint, with
                             Anthropic/OpenAI dialect fallback and a stderr
                             "receipt" line for evidence
scripts/tier_resolve.py     answers what each of the four tiers resolves TO on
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
references/benchmarks.md   grounding tier assignments in Artificial Analysis
                             indices, and how to QUERY them rather than
                             recall them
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
install.py                  installs the skill into Claude Code and/or
                             Antigravity; --list for a dry run
CONTRIBUTING.md             the evidence rule: claims are backed by a run
docs/DISCUSSIONS_SEED.md    six open questions from building this
```

This skill now lives in a larger repository, under `routing/`, and its checks --
the six suites, shellcheck, the exec-bit and LF guards, the guard that the
private notes file is never committed -- moved with it into that repository's
single gate, `scripts/gate.py`, run from the repository root. That is also where
CI lives now (`.github/workflows/test.yml`); there is no `routing/.github/`.

Local development here uses the repository root:
`python scripts/gate.py`, or `python routing/tests/test_call_local.py` for one
suite on its own.

## Requirements

`bash`, `curl`, `python3` (stdlib only, no pip installs) for the bundled
script. The skill itself works with whatever local engine and cloud backends
are actually available — nothing here requires a particular local engine.

## License

MIT — see [LICENSE](./LICENSE).
