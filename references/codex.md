# Codex CLI — capabilities, model selection, and full surface

Read this before routing work to Codex. `SKILL.md` says *when* to use Codex;
this says *which model* and *which command*.

---

## 1. Pick the model by capability, not by quota

**Choosing a model is a capability decision you make, not an availability
question you escalate to the user.** These models have published, distinct
strengths — use them. Only ask the user if a call actually fails on quota.

**Before trusting a specific slug below, confirm it still exists:**
`scripts/codex_models.sh --list`. The *reasoning* in this table — which job
shape wants which tier — is durable. The *slugs* are not; OpenAI renames and
retires them, and this table has no mechanism of its own to notice. See §2 for
what `codex_models.sh` actually reads and how fresh it is.

| Task | Model (verify the exact slug live) | Why |
|---|---|---|
| **Bulk grunt work** — tagging, classifying, field extraction, ticket/log summaries, short routine drafts | `gpt-5.6-luna` | Purpose-built for high-volume, well-defined, rule-clear jobs. Cheapest and fastest. This is literally its design brief and it maps exactly onto what this skill calls grunt work. |
| **Serious code review, audits, long agentic runs** | `gpt-5.6-sol` | Flagship. Leads the Coding Agent Index; best long-horizon completion *and* the fewest tokens to get there. |
| **Balanced one-shot work**, not long-horizon | `gpt-5.6-terra` | GPT-5.5-level quality at roughly half the cost — but see the trap below. |
| Prior generation | `gpt-5.5` | No reason to prefer it over Terra/Sol unless reproducing older behavior. |
| **Images, very large contexts, fast interactive iteration** | **nothing in this machine's list** | Two rows used to sit here — a vision-capable 400k-context mini model and a latency-optimized `codex`-branded one. Neither is in the live list any more (checked 2026-09-23 against `codex_models.sh --list`), and naming a slug this machine's Codex does not offer is how a batch fails at the first call. Route those jobs elsewhere: a vision-capable local model (`references/local-backends.md`) or Antigravity (`references/cross-agent.md`). |

*Verified 2026-08-10: the slugs this table names are present in the live cache on
this machine; the two rows that are gone were checked against the same list on
2026-09-23 and are gone.* The cache also carries entries this table does not
pick from — an internal review model of Codex's own, and a routing alias — and
`codex_models.sh`'s default output lists everything in the cache: this table's
curation is what says which entries are worth picking from, not the cache
itself. An entry in the cache that is not named here is unnamed on purpose, not
forgotten.

### Two traps worth knowing

**Terra is a false economy for long agentic runs.** It is cheaper per token,
but on long-horizon coding it passed 40.7% of tasks at ~55,600 output tokens
each, against Sol's 63.7% at ~21,000. That's ~2.7x the tokens for fewer
completions — Sol is *cheaper in total* and better. Cheaper-per-token is not
cheaper. Prefer Sol for anything agentic and multi-step.

**Luna's long-context recall collapses.** ~41% versus ~91% for Sol and ~90%
for Terra. Superb for high-volume well-defined items; do not point it at large
codebases, multi-document synthesis, or anything needing recall across a big
context. Keep Luna's inputs small and self-contained.

**The latency model is no longer offered.** The `codex`-branded spark model this
section used to warn about — text-only, 128k context, built for
iterate-while-you-watch loops, off-label for long unattended jobs — is not in
the live list as of 2026-09-23. So there is no fast interactive row in the table
above, and an interactive edit loop should not be routed to Codex on the
strength of a remembered slug. Confirm with `--list` before you reach for one.

### Pairing rule

When Codex both writes and reviews, use **different lineages**: let Terra
implement and `gpt-5.6-sol` review. A model reviewing its own output shares its
blind spots.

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
scripts/codex_models.sh --model gpt-5.6-sol   # one model, full detail incl. context window
scripts/codex_models.sh --list             # slugs only
```

**What `--list` prints here is also on disk as a capture:**
`tests/fixtures/codex-models-list.txt` — 7 slugs, taken 2026-09-23. It is
another suite's pinned input, so it is deliberately left as captured, and it
does **not** match the live list read the same day: the command printed **6**
slugs, without `gpt-6-astra`. Two counts for one day means the capture is a
photograph of an earlier state of the cache, not of now — which is the whole
reason this file's tables are keyed to the live command and not to that file.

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

`review` does **not** share `exec`'s flags. Verified 2026-08-08:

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
| `-i, --image <FILE>...` | vision input. Which models accept it is a fact about the live list, not about this table: the vision-capable mini model this row used to name is gone from the cache as of 2026-09-23, and `references/cross-agent.md` is the better route for image work here |
| `-s, --sandbox <MODE>` | **keep `read-only` for questions and reviews.** Default is workspace-write with approval=never — it *will* edit files. |
| `-C, --cd <DIR>` / `--add-dir` | scope which directories are visible |
| `-p, --profile <NAME>` | layer `$CODEX_HOME/<name>.config.toml` over the base config |
| `--ephemeral` | don't persist the session |
| `--skip-git-repo-check` | needed outside a git repo |

### Canonical calls

```bash
# review — DIFF review. Note: NO -m, NO -s. Model goes through -c model=...
codex review -c model="gpt-5.6-sol" --commit <SHA>      # a specific commit
codex review -c model="gpt-5.6-sol" --uncommitted       # working tree
codex review -c model="gpt-5.6-sol" --base main         # vs a branch
codex review -c model="gpt-5.6-sol" "Correctness only"  # free-text, no selector

# batch item with structured output -- note the stdin redirect, it is required
codex exec -m gpt-5.6-luna -s read-only --skip-git-repo-check \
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
