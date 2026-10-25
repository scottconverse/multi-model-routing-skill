# Backend call details (Ollama Cloud, OpenCode Zen, Antigravity)

Read this before the first OpenCode Zen or Antigravity (`agy`) call in a session.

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

- **No API key and no account.** `GET /v1/models` lists 61 models; the ones
  ending `-free` cost nothing. *Verified 2026-08-09 from this machine:* a
  one-word reply in **9.1 s**, `[receipt] in=88 out=21`, no credentials sent.
- **Use it when no local model fits and the work is not sensitive.** It is free,
  so it beats spending ChatGPT or Claude quota. On the open benchmark data
  `deepseek-v4-flash-free` scores **152.53**, above `gpt-5.4-mini` at 148.91 —
  a paid tier further down this ladder. Check with `scripts/benchmarks.sh`
  rather than trusting that number's freshness.

### Antigravity (`agy`)

```bash
agy -p "task" --model gemini-3.6-flash-low
agy -p "task" --model <M> --output-format json --json-schema schema.json
```

**The best structured-batch surface on this machine** — verified 2.1 s for a
schema-validated classification, with a token receipt in the same JSON.

- `agy models` lists what's available — free, first-class, no equivalent in
  Codex. Use it instead of guessing.
- Reaches models nothing else here does: **Gemini** and **GPT-OSS 120B**, plus
  Claude Sonnet/Opus 4.6 on a **separate meter from Claude quota**.
- ⚠️ It injects a large system prompt — ~27k input tokens even for a one-line
  request. Fast and structured, but not cheap per item; for very large batches
  weigh it against a local model.
- Details and flags: `references/cross-agent.md`.
