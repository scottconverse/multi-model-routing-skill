# Backend call details (OpenCode Zen, Antigravity)

Read this before the first OpenCode Zen or Antigravity (`agy`) call in a session.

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
