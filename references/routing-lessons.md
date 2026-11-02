# Running Claude Code on local weights

Part of `claude-model-routing-1024`, which is specific to Claude Code as the
host. Read this only before trying to run Claude Code itself on local weights via `ANTHROPIC_BASE_URL`.

The one thing that does NOT work is *replacing your own inference backend* with
a local server — running Claude Code itself on local weights via
`ANTHROPIC_BASE_URL`, rather than calling out to them. That path is
protocol-compatible (compatible local servers accept every field Claude Code sends) but
impractical: a large system prompt costs ~42 s of prompt processing per call on
a small model, and Claude Code makes several calls per turn. Two attempts never
finished in 5 minutes. Calling local models = yes. Being one = no. Full
findings in `references/cross-agent.md`.
