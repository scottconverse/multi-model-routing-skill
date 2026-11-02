# Backend call details (Ollama Cloud, OpenCode Zen, Antigravity)

Claude Code is the host; these are backends it reaches out to. Read this before
the first Ollama Cloud, OpenCode Zen or Antigravity (`agy`) call in a session.
If you are Codex or Antigravity running this skill, you are one of the backends
Claude calls, not the caller: use this file for the endpoints you can reach
yourself.

### Ollama Cloud — the `cloud` tier, same daemon, metered

The Ollama daemon on this machine serves two kinds of model from one address,
and the difference is in the tag — not in the URL, the script, or the dialect:

- a plain tag (`qwen3.6:8b`) is the **`local`** tier: free, on this machine,
  `free-local` in the resolver's record;
- a tag ending `:cloud` (`deepseek-v4.1-flash:cloud`) is the **`cloud`** tier:
  Ollama runs it on its own hardware on the other side of the same API and
  bills **your Ollama credit, per token** — `ollama-credit` in the record.

The daemon's own listing is the discovery source: the entries carrying a
`remote_host` are the cloud tier, the ones without it are the local tier. On this machine
(2026-10-24) Ollama owns `http://127.0.0.1:11434` and LM Studio owns
`127.0.0.1:1234`. Ports differ per machine, so the resolver probes both
addresses and identifies Ollama by its reply, not by the port number.
`python3 scripts/tier_resolve.py --tier cloud --json` prints which `:cloud`
model this machine would pick and why.

```bash
CALL_LOCAL_DIALECT=openai scripts/call_local.sh \
  http://127.0.0.1:11434 deepseek-v4.1-flash:cloud "your prompt" 1024
```

- **Price, `deepseek-v4.1-flash`** (checked 2026-10-24 on ollama.com/pricing),
  per million tokens:

  | | Input | Cached input | Output |
  |---|---|---|---|
  | Peak | $0.30 | $0.006 | $1.20 |
  | Off-peak | $0.15 | $0.003 | $0.60 |

  Off-peak is everything outside 12:00-18:00 UTC on weekdays, plus all
  weekend. Batch work that can wait should prefer off-peak: it is half price.
- **Agentic route, as an example.** One way to drive this model as an agent is
  through Codex with a profile, not a requirement:

  ```bash
  codex exec -p ollama-deepseek -s read-only --skip-git-repo-check     -o <out.md> -C <dir> - < <brief.md>
  ```

  Scott's profile is `~/.codex/ollama-deepseek.config.toml`: model
  `deepseek-v4.1-flash:1017-cloud`, reasoning low, web search on, and the `rea`
  MCP server off because its 57K-token tool schema overflowed the context.
  Any profile that points Codex at an Ollama model will do.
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

- **No API key and no account.** `GET /v1/models` lists 61 models; the ones
  ending `-free` cost nothing. *Verified 2026-08-09 from this machine:* a
  one-word reply in **9.1 s**, `[receipt] in=88 out=21`, no credentials sent.
- **Use it when no local model fits and the work is not sensitive.** It is free,
  so it beats spending ChatGPT or Claude quota. On the open benchmark data
  `deepseek-v4-flash-free` scores **152.53**, above `gpt-5.4-mini` at 148.91 —
  a paid tier further down this ladder. Check with `scripts/benchmarks.sh`
  rather than trusting that number's freshness.

### Antigravity (`agy`)

Locate `agy` on PATH, or ask the user where it is installed; do not assume a
path.

```bash
agy -p "task" --model gemini-3.6-flash-low
agy -p "task" --model <M> --output-format json --json-schema schema.json
```

**The best structured-batch surface on this machine** — verified 2.1 s for a
schema-validated classification, with a token receipt in the same JSON.

- `agy models` lists what's available — free, first-class, no equivalent in
  Codex. Use it instead of guessing.
- Reaches models nothing else here did on the Sep 23 listing (Gemini, GPT-OSS,
  and Claude models on a **separate meter from Claude quota**). Names change;
  run `agy models` for today's offer and do not take any name from this file.
- ⚠️ It injects a large system prompt — ~27k input tokens even for a one-line
  request. Fast and structured, but not cheap per item; for very large batches
  weigh it against a local model.
- Details and flags: `references/cross-agent.md`.
