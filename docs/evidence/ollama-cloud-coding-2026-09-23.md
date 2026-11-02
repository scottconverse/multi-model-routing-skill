# Ollama Cloud coding test — 2026-09-23

Real bugs from real open-source Python projects (SWE-rebench V2, created June–July 2025).
Each model ran as a coding agent (Claude Code, headless, pointed at Ollama) on its own copy of the repo.
Hidden upstream tests graded each fix. One try per model per bug. 25-minute limit.

8 bugs ran. `yt-dlp-13361` was DROPPED from scoring: its hidden test checks a thumbnail-URL change
in `common.py` that the issue (an ok.ru extraction error) never mentions. 0 of 15 models fixed it.
Scores below are out of the 7 fair bugs.

| Model | Fixed (of 7) | Avg minutes | Est. cost, all 8 runs | Price $/M in / out |
|---|---|---|---|---|
| deepseek-v4.1-flash | 7 | 1.5 | $0.20 | 0.30 / 1.20 |
| glm-5.3 | 7 | 2.3 | $1.60 | 1.40 / 4.40 |
| kimi-k3 | 7 | 3.1 | $2.63 | 3.00 / 15.00 |
| minimax-m3 | 7 | 3.4 | $1.85 | 0.60 / 2.40 |
| glm-5.3-flash | 6 | 1.8 | $0.29 | 0.15 / 0.50 |
| glm-5.2 | 6 | 3.0 | $1.83 | 1.40 / 4.40 |
| deepseek-v4-pro | 6 | 3.9 | $13.66 | 1.32 / 3.96 |
| kimi-k2.7-code | 6 | 7.5 | $3.85 | 0.95 / 4.00 |
| deepseek-v4-flash | 5 | 6.3 | $5.08 | 0.44 / 1.32 |
| kimi-k2.6 | 4 | 11.9 | $1.59 (6 runs) | 0.95 / 4.00 |
| gpt-oss:120b | 2 | 5.1 | $1.26 (7 runs) | 0.15 / 0.60 |
| qwen3.5:397b | 2 | 8.1 | $13.50 | 0.60 / 3.60 |
| nemotron-3-super | 1 | 11.4 | $0.24 (6 runs) | 0.015 / 0.60 |
| gemma4:31b | 0 | 1.4 | $0.43 | 0.14 / 0.40 |
| mistral-large-3 | 0 | 3.3 | $1.69 | 0.50 / 1.50 |

Cost is an ESTIMATE from token counts in each agent log x Ollama's peak prices; it assumes cache reads bill
at the cached-input price. The Ollama usage page is the real number. Total estimate: ~$50.

Limits:
- One try each. 7 vs 6 is one bug — could be luck. The top 4 tied; this test cannot separate them.
- Bugs are from mid-2025; newer models may have seen the fixes in training.
- mistral-large-3 never edited a file in any run: it cannot drive this agent.

Files: tasks\ (bugs + grade.ps1), runs\<model>\<bug>\ (model.diff, agent.json, grade.log), run.py, summary.py.

---

## Provenance (added when this copy was committed)

This file is a **verbatim copy** of the measurement the cloud tier's shipped
preference order is sourced from — `routing/references/tier-preferences.json`
names `deepseek-v4.1-flash`, then `glm-5.3`, `minimax-m3`, `kimi-k3`, and every
one of those entries carries this run as its `source`.

It was copied from `scratchpad/real/RESULTS.md`, a path in the session that
produced it and one that does not exist in this repository. A preference whose
source cannot be read by the person installing the skill is a preference with no
source, so the evidence travels with the claim.

Two things about it that the copy cannot fix, recorded here rather than left to
be discovered:

- **The `Files:` line above names paths from the machine that ran the test.**
  They are not in this repository, and they are left exactly as written because
  this is a copy rather than a rewrite. The table, the limits and the cost note
  are the parts this product leans on.
- **Nothing here was re-measured.** The copy carries the same date (2026-09-23)
  and the same caveats the original did: one try per model per bug, a 7-versus-6
  gap is a single bug, and the four models at 7/7 could not be separated by this
  run. Re-read `references/tier-preferences.json`'s own note before trusting an
  entry more than a month old.
