# Local notes setup and model fit guide

Read this when `references/local-notes.md` does not exist (fresh clone), or before picking a model to pull when no installed model fits.

## Fresh-clone setup of local-notes.md

That file is git-ignored — it describes one machine, so it stays out of
version control. On a fresh clone it won't exist yet: copy
`references/local-notes.example.md` to `references/local-notes.md` and fill it
in as you learn things.

## Rough fit guide

Rough fit guide (verify against current reality): general/summarization →
mid-size instruct model; code grunt work → a coder-tuned variant; vision → a
VL model; long-context sweeps → whatever holds the largest stable context on
this hardware.
