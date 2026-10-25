# Codex CLI — capabilities, model selection, and full surface

Claude Code is the host this skill runs in; Codex is a backend Claude reaches
out to (`codex exec`, `codex review`, or `codex mcp-server`). Read this before
routing work to Codex. `SKILL.md` says *when* to use Codex; this says *which
model* and *which command*. If you are Codex yourself, running this skill from
`~/.codex/skills/`, you are the backend: skip the routing-to-Codex advice and
use the sections on commands and flags only as a description of your own CLI.

---

## 1. Pick the model by role, not by slug

**Choosing a model is a capability decision you make, not an availability
question you escalate to the user.** Only ask the user if a call actually
fails on quota.

**Slugs are not durable; roles are.** OpenAI renames and retires slugs between
generations, and this table has no mechanism of its own to notice. So the table
below is keyed to a *role* and names the slug filling it **as of 2026-10-24**,
read from `scripts/codex_models.sh --list` that day. Run that command before
trusting a slug (§2 says what it reads and how fresh it is).

Live list, 2026-10-24: `gpt-6.1-sol` (described as the "latest workhorse"),
`gpt-6-astra`, `gpt-6-sol`, `gpt-reserve`, `gpt-6-luna`, `gpt-5.6-sol`,
`gpt-5.6-terra`, `gpt-5.6-luna` (the three 5.6 entries described as "older"),
and `codex-auto-review`.

| Role | Slug today (2026-10-24) | Why / evidence |
|---|---|---|
| **Everyday, serious work** — code review, audits, long agentic runs | `gpt-6.1-sol` | The list calls it the latest workhorse. Measured: passed all four tickets of the Oct 24 repository benchmark (see below). |
| **Small bounded job** — tagging, classifying, field extraction, short routine drafts | `gpt-6-luna` | The Luna line is the small, cheap tier. Keep inputs small and self-contained. In the Oct 24 benchmark it completed 3 of 4 repair tickets, so it is not a pick for hard repository work. |
| **Hard problem** | `gpt-6.1-sol` at high reasoning | No separate hard-problem slug has been benchmarked; `gpt-6-astra` and `gpt-reserve` are unmeasured (below). |
| **Review** | `gpt-6.1-sol` for the diff review, from a different lineage than the model that wrote the code (see Pairing rule). `codex-auto-review` is Codex's own internal review model, not a routing pick. | |
| Not yet benchmarked, **no role assigned** | `gpt-6-astra`, `gpt-reserve`, `gpt-6-sol` | Present in the list; nothing measured here. Do not route to them on the strength of the name. |
| Older generation | `gpt-5.6-sol`, `gpt-5.6-terra`, `gpt-5.6-luna` | Marked "older" in the list. Kept only to reproduce 5.6-era results or the measurements below. |
| **Images, very large contexts, fast interactive iteration** | **nothing identified in this list** | The vision-capable mini and latency-optimized models earlier versions of this table named are gone from the list. Route those jobs elsewhere: a vision-capable local model (`references/local-backends.md`) or Antigravity (`references/cross-agent.md`). |

### Measured rows — Scott's repository benchmark, 2026-10-24

Four repository-repair tickets with withheld, strict acceptance checks
(source: `C:\Users\scott\Documents\Codex\2026-10-24\ui\outputs\repository-benchmark\report.md`):

| Model · reasoning | Result | API-equivalent cost |
|---|---|---|
| `gpt-6.1-sol` · high | passed all four tickets | $0.88515 |
| `gpt-5.6-terra` · medium | failed strict acceptance on GeneralGraph at 23/24 scenario groups (the dense random graph's exact weight objective) | $0.91477 |
| `gpt-6-luna` · xhigh | complete on 3 of 4 tickets; the fourth (GeneralGraph) incomplete, run interrupted with no usage receipt | lower bound only; the fourth ticket has no cost |

Sol 6.1 cost slightly less than Terra 5.6 and passed what Terra did not. One
benchmark of four tickets is a small sample; treat it as direction, not law.

### Two traps — **measured on the 5.6 generation**

These came from published long-horizon benchmarks of the 5.6 models, not from
the 6.x slugs above. Whether they hold for the 6.x line is **unmeasured**.

**Terra (5.6) was a false economy for long agentic runs.** It was sold as
GPT-5.5-level quality at roughly half the cost, and it is cheaper per
token, but on long-horizon coding `gpt-5.6-terra` passed 40.7% of tasks at
~55,600 output tokens each, against `gpt-5.6-sol`'s 63.7% at ~21,000. That's
~2.7x the tokens for fewer completions. Cheaper-per-token is not cheaper. The
Oct 24 benchmark row above points the same way.

**Luna's (5.6) long-context recall collapsed.** ~41% versus ~91% for
`gpt-5.6-sol` and ~90% for `gpt-5.6-terra`. Superb for high-volume
well-defined items; do not point it at large codebases, multi-document
synthesis, or anything needing recall across a big context. Re-measure before
assuming `gpt-6-luna` fixed it.

**No latency model is offered.** The `codex`-branded fast interactive model
earlier versions warned about is not in the list. Confirm with `--list` before
you reach for one.

### Pairing rule

When Codex both writes and reviews, use **different lineages**: let one model
implement and a different one review. A model reviewing its own output shares
its blind spots.

---

## 2. Model discovery — what's authoritative

**Task creation is the only authority.** A model either accepts a request or
returns a clean validation error. Everything else on disk is a cache that can
be stale or wrong.

| Source | Value | Trust |
|---|---|---|
| Actually running a task | definitive | **authoritative** |
| `codex doctor` | active model, auth mode, MCP count, install health | high — reflects live config. **Does NOT refresh the model cache** — verified 2026-08-10, running it left `models_cache.json`'s mtime untouched. |
| `~/.codex/config.toml` | the configured default (`model = …`) | high, but it's a *default*, not a capability list |
| `~/.codex/models_cache.json`, read via **`scripts/codex_models.sh`** | server-fetched list + etag, refreshed on a real `codex exec` call (verified: mtime moved exactly when one ran) | **medium.** On 2026-08-08 this was low-trust here — stale, and missing `base_instructions` broke the CLI's own loader. Re-checked live 2026-08-10 (client 0.145–0.147): fresh (age 0.0 days), complete, all 33 fields including `base_instructions` present, 9 models. Both findings are kept — the earlier failure may recur on a different Codex version or a colder cache, so still treat this as a fast, free **narrowing** step, never as final proof a model will accept a real call. |

**How to read the cache without hand-parsing JSON:**

```bash
scripts/codex_models.sh                    # every model: slug, name, description
scripts/codex_models.sh --model gpt-6.1-sol   # one model, full detail incl. context window
scripts/codex_models.sh --list             # slugs only
```

**What `--list` prints is also on disk as a capture:**
`tests/fixtures/codex-models-list.txt` — the 9 slugs the command printed on
2026-10-24, kept as the real command output. Other suites pin it as input. A
capture is a photograph of the cache on one day; this file's tables are keyed
to the live command, not to that file.

If the cache is missing or looks stale, the fix is **one real `codex exec`
call** — not `codex doctor`, which was the first thing tried here and verified
not to help.

**Get the IDs exactly right.** A wrong ID returns
`400 invalid_request: model not supported with a ChatGPT account` — which
reads like "no access" but means "no such model." That exact mistake produced
a false "sol/terra/luna unavailable" conclusion here on 2026-08-08: the IDs
tried were from a `codex`-branded family that no longer exists, while the ones
`--list` prints worked all along. Take the ID from that output, never from a
remembered family name.

A rejection costs **zero tokens** (rejected at validation). A success costs
real quota — roughly 10k+ even for a trivial prompt. So probing an ID you
believe is wrong is free; probing broadly is not.

---

## 3. Commands beyond `exec`

(Claude Code runs these through its shell tool. If you are Codex, these are
your own commands.)

| Command | Use it for |
|---|---|
| `codex exec` | the general non-interactive workhorse |
| `codex review` | **purpose-built DIFF review** — reviews uncommitted changes, a commit, or a branch. Not a general file reviewer; see the syntax trap below. |
| `codex mcp-server` | run Codex **as an MCP server over stdio** — the native integration path, instead of shelling out and scraping stdout |
| `codex mcp` | manage external MCP servers Codex itself can reach |
| `codex doctor` | diagnose install, config, auth, runtime — also the cheapest discovery probe |
| `codex plugin list` | what plugins are installed and enabled |
| `codex apply` | apply the agent's last diff as `git apply` |
| `codex resume --last` / `codex fork` | continue or branch a previous session |
| `codex sandbox` | run a command inside Codex's sandbox |

### `codex review` syntax traps — all three cost a failed run here

`review` does **not** share `exec`'s flags. Verified 2026-08-08, and
re-checked 2026-10-24 against `codex review --help` (no `-m`, no `-s`):

1. **`-m` is rejected** — `error: unexpected argument '-m' found`. Pass the
   model as `-c model="..."` instead.
2. **`-s/--sandbox` doesn't exist either.** Its whole surface is `-c`,
   `--uncommitted`, `--base <BRANCH>`, `--commit <SHA>`, `--title`,
   `--enable`/`--disable`, `--strict-config`.
3. **A free-text prompt is mutually exclusive with `--commit`** —
   `error: the argument '--commit <SHA>' cannot be used with '[PROMPT]'`. Pick
   a diff selector *or* a prompt, not both.

It reviews a **diff**, not arbitrary files. To review a file that isn't part of
a diff, `codex exec` is the correct tool — `review` has no way to target one.

*Worth the call:* run against a real commit here, it returned two genuine
documentation defects with file:line references and P-level severities that
`exec` had not surfaced. Slow, though — 5 m 54 s.

## 4. `codex exec` flags that matter here

| Flag | Why it matters |
|---|---|
| `-m, --model <MODEL>` | first-class model selection — prefer over `-c model=…` |
| `--output-schema <FILE>` | **JSON Schema for the final response.** For batch routing this is the difference between parseable results and regex-ing prose. ⚠️ **Redirect stdin (`< /dev/null`)** or `exec` blocks on `Reading additional input from stdin…` and never returns. Verified working with the redirect. |
| `-o, --output-last-message <FILE>` | write the final message to a file — clean capture, no stdout scraping |
| `--json` | streaming JSON events |
| `--oss --local-provider <ENGINE>` | **run Codex's agent loop against a local model.** Query the installed CLI's live help for supported values, then pass the engine selected by the largest usable local model inventory. |
| `-i, --image <FILE>...` | vision input. Which models accept it is a fact about the live list, not about this table: the vision-capable mini model this row used to name is gone from the cache, and `references/cross-agent.md` is the better route for image work here |
| `-s, --sandbox <MODE>` | **keep `read-only` for questions and reviews.** Default is workspace-write with approval=never — it *will* edit files. |
| `-C, --cd <DIR>` / `--add-dir` | scope which directories are visible |
| `-p, --profile <NAME>` | layer `$CODEX_HOME/<name>.config.toml` over the base config |
| `--ephemeral` | don't persist the session |
| `--skip-git-repo-check` | needed outside a git repo |

### Canonical calls

```bash
# review — DIFF review. Note: NO -m, NO -s. Model goes through -c model=...
codex review -c model="gpt-6.1-sol" --commit <SHA>      # a specific commit
codex review -c model="gpt-6.1-sol" --uncommitted       # working tree
codex review -c model="gpt-6.1-sol" --base main         # vs a branch
codex review -c model="gpt-6.1-sol" "Correctness only"  # free-text, no selector

# batch item with structured output -- note the stdin redirect, it is required
codex exec -m gpt-6-luna -s read-only --skip-git-repo-check \
  --output-schema schema.json -o out.json "Classify this record: ..." < /dev/null

# Codex's agent loop against a free local model
codex exec --oss --local-provider <ENGINE> -m <MODEL> -s read-only "..."
```

---

## 5. Codex Desktop plugins

`codex plugin list` shows what's enabled. A typical install carries
`computer-use`, `browser`, `chrome`, `github`, `documents`, `spreadsheets`,
`presentations`, `pdf`, `sites`, `visualize`, `template-creator`, plus any
personal marketplace plugins.

**Verified 2026-08-08: they DO reach `codex exec` runs**, not just the Desktop
app. A schema-constrained `codex exec` run reported 13 tools available
including document, spreadsheet, presentation and PDF authoring. (Tool count
is the model's own report of its toolset, but it matches `codex plugin list`.)
So `exec` is not a bare text endpoint — it carries the plugin surface with it.

---

## Sources

Model capability claims come from published benchmarks and OpenAI's own
documentation, not from this machine:
Artificial Analysis Coding Agent Index and Intelligence Index, Terminal-Bench
2.1, SWE-Bench Pro, BrowseComp, OSWorld 2.0, and OpenAI's model announcements.
Re-check them — this landscape moves monthly, and a stale capability claim is
worse than none.
