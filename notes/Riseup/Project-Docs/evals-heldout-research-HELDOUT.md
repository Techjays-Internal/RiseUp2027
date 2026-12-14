---
tags:
  - rise-up-2027
  - standup-copilot
  - project-doc
source: "evals/heldout-research/HELDOUT.md"
updated: 2026-12-18
---

> [!info] Mirrored from `evals/heldout-research/HELDOUT.md` — edit the source file, not this copy.
> Back to [[Project-Docs|Project Docs]] · [[Rise-Up-2027-Index|Rise Up 2027 Index]]

# Held-out research set: frozen, run once at the end

A corpus of six meetings for a new fictional project ("Northwind") and seven questions,
written on 2026-12-14 **before any Week 3 tuning**. The Ask agent was developed against the
Acme corpus only and has never seen these meetings.

- The CLI refuses to run this suite unless `--final` is passed:
  `python -m standup_copilot eval-research --suite evals/heldout-research/suite.json --final --out evals/results/heldout-research`
- Each final run is saved under `evals/results/heldout-research/`.
