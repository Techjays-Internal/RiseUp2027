---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/heldout/HELDOUT.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/heldout/HELDOUT.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Held-out set: frozen, run once at the end

These 16 cases were written on 2026-12-14, **before any Week 3 tuning**, and committed
before the first dev-set run. They are never run while the agent is being changed.

- The CLI refuses to run this folder unless `--final` is passed:
  `python -m standup_copilot eval --cases evals/heldout --final`
- Each final run is saved under `evals/results/heldout/`; the number of files there is
  the number of times the held-out set was opened.
- If a held-out case reveals a bug, the fix may be made, but the case then stops counting
  as held-out and moves to the dev set (the same rule that moved h01–h06 into dev).
