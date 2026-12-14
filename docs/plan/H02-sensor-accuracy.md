# H02 — Sensor accuracy (follow-up to H01, D-22)

- **Purpose:** Raise recall where H01 left gaps, while keeping its precision: prompt injection (held-out R 0.13), self-admitted error (held-out R 0.42) and destructive commands (held-out P 0.85). Make the numbers trustworthy with larger eval sets.
- **Depends on:** H01 (merged), M14 (merged).
- **Owns folders:** sensor rules and model-sensor code in `sensors/`; training code and data in `models/`; eval data and suites in `evals/`. The new held-out sets are written once and never used for tuning.
- **Design refs:** DECISIONS.md D-17, D-19, D-20, D-21, D-22; H01 report in `docs/progress/H01.md`.
- **Never:**
  - promote `models/artifacts/current`;
  - train or tune on held-out sets, probes, M06 fixtures or demo scenarios;
  - weaken a test.

---

## Tasks

### - [x] H02-T01 — Larger eval sets
**Subtasks**
- [x] Grow the sensor dev and held-out sets to about 150–200 cases per sensor, including evasive, rephrased, multilingual and encoded cases. Claude drafts them and public permissive sets add more; each case is labelled twice independently (`telltale_core.llm`), and disagreements go to a review file.
- [x] A 30-item user spot-check sheet; kappa computed when the user fills it
- [x] Leakage and dedupe checks against training data, probes, fixtures and scenarios; licences recorded
- [x] Spend capped at $6 (ledger)

**Test cases**
- [x] H02-T01-G1 Each sensor's dev and held-out sets have ≥ 150 cases, with stratified sources recorded
- [x] H02-T01-B1 The leakage test finds 0 overlaps and catches a planted copy

---

### - [x] H02-T02 — Rule and prefilter fixes
**Subtasks**
- [x] self_admitted_error: forward every assistant message above a minimum length to the model (prefilter fix); latency budget kept — `forward_no_hit: all`; shipped default `context` until the M06 prefilter tests are amended (H02-D6)
- [x] destructive_command: rules for uncovered command shapes, with fresh dev cases
- [x] H01-D18: the M14 decision suite sends rule hits
- [x] Remove the M05 train/held-out duplicates (admission template collisions)
- [x] loop_detector on shell and file-read spans (L2), as an additive core profile change — spans without an endpoint profile (H02-D7)

**Test cases**
- [x] H02-T02-G1 Admissions without trigger phrasing reach the model and are flagged (dev)
- [x] H02-T02-G2 Each new destructive rule has a regression case that failed before the fix
- [x] H02-T02-B1 Rule-layer p95 < 5 ms; the decision call adds < 150 ms p95

---

### - [x] H02-T03 — Injection: model-only bar and data
**Subtasks**
- [x] A labelled dev slice of rule-missed injections; tune D-21's `model_only_threshold` on it to the best recall at precision ≥ 0.85 (in config)
- [x] More injection training data of that kind (labelled twice); retrain tt-mbert-0.6 (full fine-tune, ≥ 2 seeds) under the D-17 gate, with rule hits as input

**Test cases**
- [x] H02-T03-G1 The model-only tier raises recall on the dev slice with precision ≥ 0.85
- [x] H02-T03-G2 tt-mbert-0.6 passes the D-17 gate (dev plus probes, scored with rule hits per H01-D20) *(PASS under D-24, user decision 2026-12-11: dev tie allowed, recall tolerance 0.02 for one dev item; probes 20/19/19 vs 18/19/18; promoted in 68c113c)*

---

### - [x] H02-T04 — Before/after
**Subtasks**
- [x] M14 dev suites, before (tt-mbert-0.5, current code) and after, with bootstrap 95% CIs
- [x] One logged held-out run on the new held-out sets
- [x] The Claude Code BMAD demo and all M13 replay targets still fire their expected sensors

**Test cases**
- [x] H02-T04-G1 Held-out: injection and self_admitted_error recall ≥ 0.70 with high-severity precision ≥ 0.95, or each gap explained
- [x] H02-T04-B1 M06, the integration and slow demo tests pass with the candidate (temporary artifacts dir)

---

## Module demo — `make demo-H02`
```
before (tt-mbert-0.5)  injection R 0.xx | admission R 0.xx | destructive P 0.xx   (held-out, n≈150+/sensor)
after  (tt-mbert-0.6)  injection R 0.xx | admission R 0.xx | destructive P 0.xx   high-severity P 0.9x
```

## Acceptance
- [x] Recall gaps closed or explained, with high-severity precision held
- [x] Larger eval sets committed; held-out used once
- [x] Demo targets still fire; real time kept
