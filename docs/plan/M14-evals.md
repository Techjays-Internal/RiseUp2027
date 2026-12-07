# M14 — Evals and benchmarks

- **Purpose:** Prove every claim with numbers: an eval harness, golden sets per component, weakened-system checks (evals must fail when the system is broken), performance benchmarks, and `EVALS.md`.
- **Depends on:** M00 for the harness (T01). Each suite task lists the module it needs.
- **Provides:** `evals/` package, `make evals`, scorecard JSON + Markdown, `EVALS.md`.
- **Owns folders:** `evals/`, `EVALS.md`
- **Design refs:** Technical doc "Evaluation and testing strategy", "Performance targets"; HLD "Non-functional targets".

---

## Tasks

### - [x] M14-T01 — Eval harness *(needs M00)*
**Subtasks**
- [x] `evals/run.py`: discovers suites, runs them, writes `evals/results/<date>/scorecard.json` and `.md`
- [x] Metrics library: precision, recall, F1, FPR, latency percentiles, bootstrap confidence intervals
- [x] Dev vs held-out split handling: held-out suites need `--heldout` and log each use
- [x] Targets read from `evals/targets.yaml` (copied from the technical doc); scorecard marks pass/fail per target
- [x] `make evals` (dev only) and `make evals-heldout` — *wired by the orchestrator (`evals`, `evals-fast`, `evals-heldout`); `evals-doc` added in T06*

**Test cases**
- [x] M14-T01-G1 Dummy suite produces a scorecard with metrics and pass/fail
- [x] M14-T01-G2 Metrics match hand-computed values on a toy confusion matrix
- [x] M14-T01-B1 Running a held-out suite without `--heldout` is refused
- [x] M14-T01-B2 Suite crash is reported as `error` in the scorecard; other suites still run

---

### - [x] M14-T02 — Scanner suites *(needs M07, M08; 50-repo growth deferred, M14-D24)*
**Subtasks**
- [ ] ~~Grow golden repos from 10 to 25 (week 2) and 50 (week 3), including edge cases: dynamic model selection, wrappers of wrappers, async agents, multi-file handoffs~~ (deferred: 25 done — 10 original + 15 extended edge-case repos in `fixtures/repos/extended/`, M14-D9; growing to 50 needs another hand-labelling round (ground truth written without running the scanner) and is a post-M14 follow-up, recorded in docs/progress/M14.md)
- [x] Discovery recall/precision vs `GROUND_TRUTH.yaml`
- [x] Instrumentation success: verify pass rate, tests still passing, allowed-edit check
- [x] Naming quality: judge score + human spot-check sheet (`evals/naming_review.csv`)
- [x] Diff-scan suite: synthetic commits (add, change, rename, delete, regression, dependency change) with expected outcomes

**Test cases**
- [x] M14-T02-G1 Suite reports recall ≥ 0.95 on the current golden set (or records the gap)
- [x] M14-T02-B1 **Weakened:** disable semgrep rules → recall drops by ≥ 10 points
- [x] M14-T02-B2 **Weakened:** break the rename matcher → diff-scan suite fails the rename case

---

### - [x] M14-T03 — Sensor suites *(needs M04, M06)*
**Subtasks**
- [x] Labelled span sets per sensor (dev + held-out), including evasive cases: base64 or split secrets, indirect injection in HTML comments, chained shell commands, assert weakening via helper functions, apology filler
- [x] Per-sensor precision, recall, FPR, latency; decision-model sensors report rule-fallback scores too
- [x] Attention reduction ratio per demo session (events captured ÷ findings needing review)

**Test cases**
- [x] M14-T03-G1 Scorecard has a row for each of the 7 sensors
- [x] M14-T03-B1 **Weakened:** remove the AWS pattern → secret-leak recall drops
- [x] M14-T03-B2 **Weakened:** loop threshold set to 1,000 → loop recall drops to ~0
- [x] M14-T03-B3 **Weakened:** skip the session resolver in the SDK → session grouping check fails

---

### - [x] M14-T04 — Decision model suite *(needs M05)*
**Subtasks**
- [x] Per question: precision, recall vs rule fallback and offline LLM judge on dev; held-out once per release
- [x] Latency on CPU per question
- [x] Model card `models/MODEL_CARD.md` (data sources, splits, metrics, limits)

**Test cases**
- [x] M14-T04-G1 Comparison table generated with all three systems
- [x] M14-T04-B1 **Weakened:** swap the adapter for the base model → precision drops (or the gap is reported)

---

### - [x] M14-T05 — End-to-end and performance *(needs M13 for E2E; M01, M02, M09 for perf)*
**Subtasks**
- [x] E2E: run every scenario in replay three times; expected sensors fire every time; findings identical across runs — *`e2e.replay` suite (M14-D19): 4 targets × 3 runs, decision model up and rule fallback*
- [ ] ~~Live E2E (optional, with keys): three runs, report variance~~ (invalid: no provider API keys in this build — D-07/D-08, M14-Q4; replay E2E + the recorded Claude Code run instead)
- [x] Benchmarks: SDK overhead, proxy overhead, call→finding latency, decision-model latency, ingest throughput, full and diff scan time, storage per span, Telltale's own scan cost
- [x] Compare against targets; record measured values next to targets in `EVALS.md` — *headline table: measured, target, status, CI floor, run date per row*

**Test cases**
- [x] M14-T05-G1 Replay E2E: 3/3 identical runs for every target
- [x] M14-T05-G2 Benchmark report covers all 9 measures in the technical doc
- [x] M14-T05-B1 **Weakened:** disable the injection sensor → E2E fails for scenarios expecting injection

---

### - [x] M14-T06 — `EVALS.md` and CI
**Subtasks**
- [x] `EVALS.md`: what is measured and why, dev vs held-out, baseline vs final, weakened-system results, known gaps (honest)
- [x] CI: dev evals on PR (fast subset), full dev evals nightly; held-out never in CI — *`.github/workflows/evals.yml`, regression gate `--gate` (M14-D20, D21)*

**Test cases**
- [x] M14-T06-G1 `EVALS.md` regenerates from the latest scorecard (`make evals-doc`)
- [x] M14-T06-B1 CI fails when a dev metric drops below its target by more than the tolerance

---

## Module demo — `make demo-M14`
```
$ make demo-M14
suite                 metric         value   target  status
scanner.discovery     recall         0.97    ≥0.95   PASS
sensor.secret_leak    precision      0.98    ≥0.95   PASS
sensor.injection      precision      0.88    ≥0.85   PASS   (rule fallback 0.71, LLM judge 0.86)
sensor.test_tamper    recall         0.83    ≥0.80   PASS
e2e.replay            identical      15/15   15/15   PASS
weakened checks       dropped        9/9     9/9     PASS
sdk.overhead          p95            1.8 ms  <5 ms   PASS
scorecard → evals/results/2026-12-xx/scorecard.md
```

## Acceptance
- [x] Every target in the technical doc has a measured value or an explicit gap
- [x] Every suite has at least one weakened-system check that fails as expected — *every quality suite does: scanner (T02-B1, B2), sensors (T03-B1..B3), decision (T04-B1), E2E (T05-B1): 9/9 drop. The performance benchmarks (`perf.bench`, `perf.tokenizer`) and `tokens.calibration` measure speed/cost of the real system against fixed limits and have no weakened variant (the plan defines none for T05-G2); recorded as M14-D24*
- [x] `EVALS.md` is current and honest
