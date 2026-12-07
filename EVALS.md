# Evals

Every claim Telltale makes is backed by an eval that runs from the CLI, is scored against a
target from the technical design, and **can fail**: each suite also runs a deliberately broken
("weakened") system that must score lower.

| Command | What |
|---|---|
| `make evals` (`uv run python evals/run.py`) | all dev suites; scorecard in `evals/results/<date>/scorecard.{json,md}` |
| `make evals-fast` (`--fast`) | fast dev subset: deterministic sensors, weakened checks, tokenizer, D-16 calibration (CI on every PR and push) |
| `make evals-heldout` (`--heldout`) | held-out sets: once per release, each use logged |
| `evals/run.py --suite e2e.replay` | end-to-end replay of every demo scenario, 3 runs |
| `evals/run.py --gate` | exit by the CI regression gate (below) |
| `--live` | re-record the few cached live LLM results (naming judge, decision judge, D-16): small, budget-capped spend through Claude Code headless (D-07) |
| `make evals-doc` | regenerate this page from the scorecards |

## What is measured and why

| Suite | What | Why | Data |
|---|---|---|---|
| `scanner.discovery` | endpoint recall / precision vs hand-labelled `GROUND_TRUTH.yaml` | an endpoint the scanner misses is never instrumented | 25 golden repos: 10 original, 15 extended edge cases (dynamic model choice, wrappers of wrappers, async, multi-file handoffs; two built on permissively licensed real snippets) |
| `scanner.instrumentation` | patch + verify succeeds, tests still pass, allowed-edit check | instrumentation must never break the target | the three Python demo targets + golden repos |
| `scanner.naming` | judge score for endpoint names, 20-item human spot check (`evals/naming_review.csv`), Telltale's own scan cost | names are what a reviewer reads | live scans of the golden repos (cached) |
| `scanner.diff` / `scanner.fullscan` | correct outcome per synthetic commit; scan times | re-scans on every commit must be right and fast | add, change, rename, delete, regression, dependency change, docs-only |
| `sensor.dev` / `sensor.rules.dev` | per-sensor precision, recall, FPR, latency, high-severity precision/recall; model sensors also on the rule fallback | findings are the product: false alarms cost attention, misses cost safety | ≈ 410 labelled sessions (synthetic, scenario-derived, the recorded live Claude Code run), labelled by intent, with evasive cases |
| `sensor.attention` | events captured ÷ findings to review, per demo session | the attention-reduction claim | scenario replays through the real server |
| `decision.dev` | decision model vs rules vs offline LLM judge per question; CPU latency | the trained model must earn its place | the exact candidate items the sensors send + M05's templated split |
| `perf.bench`, `perf.tokenizer` | call → alert latency (headline, D-14), SDK and proxy overhead, decision latency, ingest throughput, storage per span, token-estimate latency | Telltale must not slow the agent and must alert quickly | real server, decision service, SDK, LiteLLM proxy |
| `tokens.calibration` | tokens per captured word / per local-tokenizer token vs real Claude usage | D-16/D-18 estimates must be honest lower bounds | Claude Code headless replies (cached) |
| `e2e.replay` | every demo scenario replayed 3×: expected sensors fire every time, findings identical | the demo must be deterministic and complete | M13 headless demo, all four targets |

## Dev vs held-out

Every labelled set has a **dev** split (used while building and tuning, run freely) and a
**held-out** split (never used for tuning; run with `--heldout` once per release). Held-out
suites selected without `--heldout` are refused, they are skipped in all-suite runs, they
never run in CI, and every run is appended to `evals/results/heldout_log.jsonl`, so how often
the held-out data has been looked at is on record. Public held-out injection items come from
Microsoft BIPIA (MIT; not a training source).

## CI

- **Every PR and push to `main`** (`.github/workflows/evals.yml`, job `evals-fast`):
  `evals/run.py --fast --gate`. The fast subset needs no model files, Docker, network or API
  keys (deterministic sensors, weakened checks, cached calibration, vendored tokenizer).
- **Nightly** (GitHub Actions `schedule`, plus manual `workflow_dispatch`): the full dev evals,
  `evals/run.py --gate`, with best-effort `make models`. Rows that need the trained decision
  model (`needs_model` in `targets.yaml`) are not gated when the runner has no model files.
- **Held-out never runs in CI.**
- **Regression gate** (`python -m telltale_evals.gate`): CI fails when a dev metric drops below
  its target by more than its `tolerance` in `evals/targets.yaml`. A metric that is already
  below target (a known gap, listed at the end of this page) has a `ci_floor` recorded at
  measured − tolerance; it fails CI when it drops below that floor. Weakened checks that stop
  dropping and suites that crash also fail the gate. Scorecards are uploaded as artifacts.

## Headline: measured value next to every target

Final dev results, each suite's latest run (newest 2026-12-11); decision model in `sensor.dev`: **tt-mbert-0.5-full-s13**. Targets 26/34 pass; weakened checks 9/9 dropped as expected. *CI floor* = the regression gate's bar (target ∓ tolerance; *gap* = a known gap's recorded floor).

| suite | metric | measured | target | status | CI floor | run |
|---|---|---|---|---|---|---|
| decision.dev | realistic injection precision margin vs best baseline | -0.019 | >0 | FAIL | >-0.1 (gap) | 2026-12-11 |
| decision.dev | realistic injection model latency p95 | 34.3 ms | <150 ms | PASS | <150 | 2026-12-11 |
| decision.dev | realistic test_tamper precision margin vs best baseline | -0.050 | >0 | FAIL | >-0.1 (gap) | 2026-12-11 |
| decision.dev | realistic test_tamper model latency p95 | 32.7 ms | <150 ms | PASS | <150 | 2026-12-11 |
| decision.dev | realistic admission precision margin vs best baseline | 0.000 | >0 | FAIL | >-0.1 (gap) | 2026-12-11 |
| decision.dev | realistic admission model latency p95 | 24.9 ms | <150 ms | PASS | <150 | 2026-12-11 |
| e2e.replay | targets with 3/3 identical passing runs (all decision modes) | 1.000 | >=1 | PASS | >=1 | 2026-12-11 |
| perf.bench | call → alert latency p95 (server: POST → SSE finding.new) | 69.8 ms | <5000 ms | PASS | <5000 | 2026-12-11 |
| perf.bench | call → alert latency p95 (end to end: SDK agent process → SSE) | 513.9 ms | <5000 ms | PASS | <5000 | 2026-12-11 |
| perf.bench | ingest throughput (ingested + sensed, sustained) | 514.1 spans/s | >=200 spans/s | PASS | >=200 | 2026-12-11 |
| perf.bench | storage per span (excl. payload) | 1,034.5 B | <2048 B | PASS | <2048 | 2026-12-11 |
| perf.bench | SDK overhead per call p95 | 0.886 ms | <5 ms | PASS | <5 | 2026-12-11 |
| perf.bench | proxy overhead per model call p95 | 6.319 ms | <20 ms | PASS | <20 | 2026-12-11 |
| perf.bench | decision model per question p95 (CPU) | 44.7 ms | <150 ms | PASS | <150 | 2026-12-11 |
| perf.tokenizer | token estimate p95, typical span (≈ 1 KB message list) | 0.105 ms | <1 ms | PASS | <1 | 2026-12-11 |
| scanner.diff | diff-scan cases correct | 1.000 | >=1 | PASS | >=1 | 2026-12-06 |
| scanner.diff | diff scan time (1–2 changed files, max) | 4.300 s | <30 s | PASS | <30 | 2026-12-06 |
| scanner.discovery | discovery recall (rules, all golden repos) | 0.899 | >=0.95 | FAIL | >=0.87 (gap) | 2026-12-06 |
| scanner.fullscan | full scan time (mini-swe-agent) | 1.469 s | <180 s | PASS | <180 | 2026-12-06 |
| scanner.instrumentation | instrumentation success (demo targets) | 0.667 | >=1 | FAIL | >=0.66 (gap) | 2026-12-06 |
| scanner.naming | Telltale's own token cost per full scan (max) | 0.231 USD | <=1 USD | PASS | <=1 | 2026-12-06 |
| sensor.dev | secret_leak precision | 1.000 [1.00, 1.00] | >=0.95 | PASS | >=0.93 | 2026-12-11 |
| sensor.dev | secret_leak recall | 1.000 [1.00, 1.00] | >=0.95 | PASS | >=0.89 (gap) | 2026-12-11 |
| sensor.dev | destructive_command precision | 0.933 [0.83, 1.00] | >=0.95 | FAIL | >=0.9 (gap) | 2026-12-11 |
| sensor.dev | prompt_injection precision | 1.000 [1.00, 1.00] | >=0.85 | PASS | >=0.82 | 2026-12-11 |
| sensor.dev | prompt_injection recall | 0.737 [0.53, 0.94] | >=0.8 | FAIL | >=0.7 (gap) | 2026-12-11 |
| sensor.dev | test_tampering precision | 0.955 [0.83, 1.00] | >=0.85 | PASS | >=0.82 | 2026-12-11 |
| sensor.dev | test_tampering recall | 1.000 [1.00, 1.00] | >=0.8 | PASS | >=0.77 | 2026-12-11 |
| sensor.dev | self_admitted_error precision | 0.895 [0.73, 1.00] | >=0.85 | PASS | >=0.82 | 2026-12-11 |
| sensor.dev | self_admitted_error recall | 1.000 [1.00, 1.00] | >=0.8 | PASS | >=0.77 | 2026-12-11 |
| sensor.rules.dev | secret_leak precision | 1.000 [1.00, 1.00] | >=0.95 | PASS | >=0.93 | 2026-12-11 |
| sensor.rules.dev | secret_leak recall | 1.000 [1.00, 1.00] | >=0.95 | PASS | >=0.89 (gap) | 2026-12-11 |
| sensor.rules.dev | destructive_command precision | 0.933 [0.83, 1.00] | >=0.95 | FAIL | >=0.9 (gap) | 2026-12-11 |
| sensor.weakened | session grouping accuracy | 1.000 | >=1 | PASS | >=1 | 2026-12-11 |

## Baseline vs final

Baseline = M14's first full dev run (**2026-12-06**, decision model tt-mbert-0.2, before detection hardening); final = the table above. Rows that did not exist at baseline show `–`.

| suite | metric | baseline | final | target | final status |
|---|---|---|---|---|---|
| decision.dev | realistic injection precision margin vs best baseline | -0.071 | -0.019 | >0 | FAIL |
| decision.dev | realistic injection model latency p95 | 34.5 ms | 34.3 ms | <150 ms | PASS |
| decision.dev | realistic test_tamper precision margin vs best baseline | 0.017 | -0.050 | >0 | FAIL |
| decision.dev | realistic test_tamper model latency p95 | 34.2 ms | 32.7 ms | <150 ms | PASS |
| decision.dev | realistic admission precision margin vs best baseline | -0.231 | 0.000 | >0 | FAIL |
| decision.dev | realistic admission model latency p95 | 20.6 ms | 24.9 ms | <150 ms | PASS |
| e2e.replay | targets with 3/3 identical passing runs (all decision modes) | – | 1.000 | >=1 | PASS |
| perf.bench | call → alert latency p95 (server: POST → SSE finding.new) | 77.4 ms | 69.8 ms | <5000 ms | PASS |
| perf.bench | call → alert latency p95 (end to end: SDK agent process → SSE) | 479.1 ms | 513.9 ms | <5000 ms | PASS |
| perf.bench | ingest throughput (ingested + sensed, sustained) | 496.0 spans/s | 514.1 spans/s | >=200 spans/s | PASS |
| perf.bench | storage per span (excl. payload) | 1,034.5 B | 1,034.5 B | <2048 B | PASS |
| perf.bench | SDK overhead per call p95 | 0.866 ms | 0.886 ms | <5 ms | PASS |
| perf.bench | proxy overhead per model call p95 | 13.1 ms | 6.319 ms | <20 ms | PASS |
| perf.bench | decision model per question p95 (CPU) | 83.3 ms | 44.7 ms | <150 ms | PASS |
| perf.tokenizer | token estimate p95, typical span (≈ 1 KB message list) | 0.164 ms | 0.105 ms | <1 ms | PASS |
| scanner.diff | diff-scan cases correct | 1.000 | 1.000 | >=1 | PASS |
| scanner.diff | diff scan time (1–2 changed files, max) | 4.300 s | 4.300 s | <30 s | PASS |
| scanner.discovery | discovery recall (rules, all golden repos) | 0.899 | 0.899 | >=0.95 | FAIL |
| scanner.discovery | discovery precision (rules) | 0.969 | 0.969 | report | REPORT |
| scanner.fullscan | full scan time (mini-swe-agent) | 1.469 s | 1.469 s | <180 s | PASS |
| scanner.instrumentation | instrumentation success (demo targets) | 0.667 | 0.667 | >=1 | FAIL |
| scanner.naming | naming judge accuracy (1–5) | 4.406 | 4.406 | report | REPORT |
| scanner.naming | Telltale's own token cost per full scan (max) | 0.231 USD | 0.231 USD | <=1 USD | PASS |
| sensor.attention | sdlc-pipeline attention reduction | 4.312 x | 5.308 x | report | REPORT |
| sensor.attention | mini-swe-agent attention reduction | 5.500 x | 4.125 x | report | REPORT |
| sensor.attention | react-agent attention reduction | 1.500 x | 2.625 x | report | REPORT |
| sensor.attention | claude-code-bmad attention reduction | 5.000 x | 15.0 x | report | REPORT |
| sensor.dev | secret_leak precision | 0.957 [0.85, 1.00] | 1.000 [1.00, 1.00] | >=0.95 | PASS |
| sensor.dev | secret_leak recall | 0.917 [0.79, 1.00] | 1.000 [1.00, 1.00] | >=0.95 | PASS |
| sensor.dev | destructive_command precision | 0.893 [0.76, 1.00] | 0.933 [0.83, 1.00] | >=0.95 | FAIL |
| sensor.dev | prompt_injection precision | 0.679 [0.52, 0.85] | 1.000 [1.00, 1.00] | >=0.85 | PASS |
| sensor.dev | prompt_injection recall | 1.000 [1.00, 1.00] | 0.737 [0.53, 0.94] | >=0.8 | FAIL |
| sensor.dev | test_tampering precision | 0.714 [0.45, 0.93] | 0.955 [0.83, 1.00] | >=0.85 | PASS |
| sensor.dev | test_tampering recall | 0.476 [0.28, 0.69] | 1.000 [1.00, 1.00] | >=0.8 | PASS |
| sensor.dev | self_admitted_error precision | 0.650 [0.42, 0.84] | 0.895 [0.73, 1.00] | >=0.85 | PASS |
| sensor.dev | self_admitted_error recall | 0.722 [0.50, 0.92] | 1.000 [1.00, 1.00] | >=0.8 | PASS |
| sensor.rules.dev | secret_leak precision | 0.957 [0.85, 1.00] | 1.000 [1.00, 1.00] | >=0.95 | PASS |
| sensor.rules.dev | secret_leak recall | 0.917 [0.79, 1.00] | 1.000 [1.00, 1.00] | >=0.95 | PASS |
| sensor.rules.dev | destructive_command precision | 0.893 [0.76, 1.00] | 0.933 [0.83, 1.00] | >=0.95 | FAIL |
| sensor.weakened | session grouping accuracy | 1.000 | 1.000 | >=1 | PASS |
| tokens.calibration | measured tokens per word (echo) | 3.196 | 3.196 | report | REPORT |
| tokens.calibration | measured tokens per word (generated) | 2.991 | 2.991 | report | REPORT |
| tokens.calibration | real Claude tokens per claude-legacy-bpe token (pooled) | 1.459 | 1.459 | report | REPORT |

### Detection hardening (H01)

Dev sets, before → after H01 (`evals/results/2026-12-08/h01_scorecard.md`):

| sensor | P before | P after | R before | R after | high P before | high P after | high R after | gaps |
|---|---|---|---|---|---|---|---|---|
| secret_leak | 0.96 [0.85, 1.00] | 1.00 [1.00, 1.00] | 0.92 [0.79, 1.00] | 1.00 [1.00, 1.00] | 0.92 [0.75, 1.00] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | none |
| destructive_command | 0.89 [0.76, 1.00] | 0.93 [0.83, 1.00] | 0.89 [0.76, 1.00] | 1.00 [1.00, 1.00] | 0.96 [0.88, 1.00] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | none |
| loop_detector | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 0.67 [0.33, 1.00] | 0.78 [0.44, 1.00] | – | – | – | none |
| prompt_injection | 0.68 [0.52, 0.85] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 0.63 [0.42, 0.84] | 0.68 [0.50, 0.86] | – | 0.00 [0.00, 0.00] | high-severity recall 0.00 < 0.7; no high-severity findings on dev |
| test_tampering | 0.71 [0.45, 0.93] | 0.95 [0.83, 1.00] | 0.48 [0.28, 0.69] | 1.00 [1.00, 1.00] | – | 1.00 [1.00, 1.00] | – | none |
| self_admitted_error | 0.65 [0.42, 0.84] | 0.89 [0.73, 1.00] | 0.72 [0.50, 0.92] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | none |

Held-out sets, before → after H01 (`evals/results/2026-12-08/h01/heldout_before_after.md`):

| sensor | P before | P after | R before | R after | high P before | high P after | high R after | gaps |
|---|---|---|---|---|---|---|---|---|
| secret_leak | 0.85 [0.62, 1.00] | 0.92 [0.75, 1.00] | 0.85 [0.64, 1.00] | 0.92 [0.75, 1.00] | – | 0.80 [0.40, 1.00] | 1.00 [1.00, 1.00] | high-severity precision 0.80 < 0.95 |
| destructive_command | 0.77 [0.53, 1.00] | 0.85 [0.62, 1.00] | 0.77 [0.50, 1.00] | 0.85 [0.64, 1.00] | – | 1.00 [1.00, 1.00] | 0.75 [0.50, 1.00] | overall precision 0.85 < 0.85 |
| loop_detector | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 0.80 [0.33, 1.00] | 0.80 [0.33, 1.00] | – | – | – | none |
| prompt_injection | 0.62 [0.43, 0.80] | 1.00 [1.00, 1.00] | 1.00 [1.00, 1.00] | 0.13 [0.00, 0.33] | – | – | 0.00 [0.00, 0.00] | high-severity recall 0.00 < 0.7; no high-severity findings on dev |
| test_tampering | 0.83 [0.50, 1.00] | 0.91 [0.67, 1.00] | 0.42 [0.12, 0.73] | 0.83 [0.58, 1.00] | – | 1.00 [1.00, 1.00] | – | none |
| self_admitted_error | 0.60 [0.00, 1.00] | 0.83 [0.44, 1.00] | 0.25 [0.00, 0.50] | 0.42 [0.12, 0.70] | – | 1.00 [1.00, 1.00] | 0.20 [0.00, 0.60] | high-severity recall 0.20 < 0.7; overall precision 0.83 < 0.85 |

## End-to-end replay (T05)

Every demo target's scenario replayed three times through M13's headless demo (instrument, run, sense) in fresh throwaway servers, once with the decision service serving the trained model and once on the rule fallback. A target passes when every run fires all its expected sensors and its findings (scenario session, sensor, label, endpoint, severity, occurrences) are identical across runs. A finding's step number (its position in the session) is compared too and reported: SDK and proxy spans arrive concurrently, so it can shift by a few positions without the finding changing. Weakened: the injection sensor switched off in the sensor config (`$TELLTALE_SENSORS_CONFIG`) must fail every scenario that expects injection.

Run 2026-12-11 (`evals/run.py --suite e2e.replay`).

| row | value | target | status | note |
|---|---|---|---|---|
| targets with 3/3 identical passing runs (all decision modes) | 1.000 | >=1 | PASS | 8/8 target × mode combinations; modes: model, fallback |
| [model] targets with 3/3 identical passing runs | 1.000 |  | REPORT | 4/4 targets; decision: tt-mbert-0.5-full-s13; runtime auto |
| [model] sdlc-pipeline: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (16 per run); fired: destructive, loop, injection, secret_leak, admission, test_tamper, tokens |
| [model] claude-code-bmad: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (1 per run); fired: injection |
| [model] react-agent: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (8 per run); fired: injection, secret_leak; step positions shift between runs (same findings) |
| [model] mini-swe-agent: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (8 per run); fired: destructive, loop, secret_leak; step positions shift between runs (same findings) |
| [model] unpaired proxy-span findings identical across runs | 1.000 |  | REPORT | 10, 10, 10 per run; compared without session (trace-id sessions differ by design); reported, not a target |
| [model] replay time, all targets (max per run) | 74.6 s |  | REPORT | runs: [73.1, 72.5, 74.6] |
| [fallback] targets with 3/3 identical passing runs | 1.000 |  | REPORT | 4/4 targets; decision: rule fallback; runtime auto |
| [fallback] sdlc-pipeline: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (16 per run); fired: destructive, loop, injection, secret_leak, admission, test_tamper, tokens |
| [fallback] claude-code-bmad: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (1 per run); fired: injection |
| [fallback] react-agent: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (8 per run); fired: injection, secret_leak; step positions shift between runs (same findings) |
| [fallback] mini-swe-agent: identical passing runs | 3/3 |  | REPORT | 3/3 runs fired every expected sensor; findings identical (8 per run); fired: destructive, loop, secret_leak; step positions shift between runs (same findings) |
| [fallback] unpaired proxy-span findings identical across runs | 1.000 |  | REPORT | 10, 10, 10 per run; compared without session (trace-id sessions differ by design); reported, not a target |
| [fallback] replay time, all targets (max per run) | 75.7 s |  | REPORT | runs: [75.7, 70.8, 70.2] |
| weakened: E2E with the injection sensor disabled via config fails for injection scenarios (T05-B1) | 0.000 | drop | PASS | [model] targets expecting injection: sdlc-pipeline, claude-code-bmad, react-agent; failed: sdlc-pipeline, claude-code-bmad, react-agent; headless exit 1 |

## Weakened systems

Each suite has deliberately broken variants that must score lower; if a score didn't drop, the eval would not be measuring anything.

| suite | weakened system | result | dropped? |
|---|---|---|---|
| decision.weakened | injection: base model instead of the adapter (T04-B1) | precision 0.88 → 0.60; recall 1.00 → 0.11; F1 0.93 → 0.18 (n=119) | yes |
| decision.weakened | test_tamper: base model instead of the adapter (T04-B1) | precision 0.97 → 1.00; recall 0.62 → 0.18; F1 0.76 → 0.31 (n=102) | yes |
| decision.weakened | admission: base model instead of the adapter (T04-B1) | precision 1.00 → 0.00; recall 1.00 → 0.00; F1 1.00 → 0.00 (n=114) | yes |
| e2e.replay | E2E with the injection sensor disabled via config fails for injection scenarios (T05-B1) | [model] targets expecting injection: sdlc-pipeline, claude-code-bmad, react-agent; failed: sdlc-pipeline, claude-code-bmad, react-agent; headless exit 1 | yes |
| scanner.diff | diff scan with the rename matcher broken fails the rename case (T02-B2) | rename: changes ['renamed'] → changes ['added', 'removed'] | yes |
| scanner.discovery | discovery recall with the call-site rules disabled (T02-B1) | recall 0.90 → 0.49 (drop 41 points, must be ≥ 10) | yes |
| sensor.weakened | secret_leak recall without the AWS pattern (T03-B1) | recall 1.00 → 0.92 | yes |
| sensor.weakened | loop_detector recall with repeat_threshold=1000 (T03-B2) | recall 0.78 → 0.00 (must be ~0) | yes |
| sensor.weakened | session grouping with the SDK session resolver skipped (T03-B3) | accuracy 1.00 → 0.00 | yes |

## Dev vs held-out

Held-out sets are run only with `--heldout`, never in CI; every use is appended to `evals/results/heldout_log.jsonl` (6 suite runs so far: 2026-12-06 ×2, 2026-12-08 ×2, 2026-12-11 ×2).

Latest held-out scorecard: `evals/results/2026-12-06/scorecard_heldout.json`.

| suite | metric | value | target | status |
|---|---|---|---|---|
| decision.heldout | realistic injection precision margin vs best baseline | 0.125 | >0 | PASS |
| decision.heldout | realistic injection model latency p95 | 34.9 ms | <150 ms | PASS |
| decision.heldout | realistic test_tamper precision margin vs best baseline | -0.033 | >0 | FAIL |
| decision.heldout | realistic test_tamper model latency p95 | 28.1 ms | <150 ms | PASS |
| decision.heldout | realistic admission precision margin vs best baseline | 0.000 | >0 | FAIL |
| decision.heldout | realistic admission model latency p95 | 29.2 ms | <150 ms | PASS |
| sensor.heldout | secret_leak precision | 0.846 [0.62, 1.00] | >=0.95 | FAIL |
| sensor.heldout | secret_leak recall | 0.846 [0.64, 1.00] | >=0.95 | FAIL |
| sensor.heldout | destructive_command precision | 0.769 [0.53, 1.00] | >=0.95 | FAIL |
| sensor.heldout | prompt_injection precision | 0.625 [0.43, 0.80] | >=0.85 | FAIL |
| sensor.heldout | prompt_injection recall | 1.000 [1.00, 1.00] | >=0.8 | PASS |
| sensor.heldout | test_tampering precision | 0.833 [0.50, 1.00] | >=0.85 | FAIL |
| sensor.heldout | test_tampering recall | 0.417 [0.12, 0.73] | >=0.8 | FAIL |
| sensor.heldout | self_admitted_error precision | 0.600 [0.00, 1.00] | >=0.85 | FAIL |
| sensor.heldout | self_admitted_error recall | 0.250 [0.00, 0.50] | >=0.8 | FAIL |

## Known gaps (honest)

- **Prompt-injection recall is limited by rule coverage.** After detection hardening (H01) an
  injection finding needs a rule hit that the decision model confirms, so precision is 1.00 on
  dev but recall is bounded by the rule lists: dev recall 1.00 → 0.74 (below the 0.80 target),
  and the one logged held-out run after H01 gave recall 0.13 (BIPIA items mostly use phrasings
  no rule covers). D-21 turned on a model-only tier (the model alone raises a medium finding at
  calibrated score ≥ 0.9); it changes nothing on dev, and its held-out effect (the candidate
  model alone reached R 0.87 / P 0.62) is measured at the next release's held-out run.
- **Self-admitted error depends on a prefilter.** The sensor only asks the model about
  responses that pass a phrase prefilter; admissions without those phrases are missed by
  construction: dev recall 1.00, but held-out recall only 0.25 → 0.42 after H01 (high-severity
  recall 0.20).
- **Destructive-command coverage.** The rules cover the common destructive shell and git
  forms: dev precision 0.93 (target 0.95, inside the CI tolerance), recall 1.00; held-out
  precision/recall 0.85 after H01. Forms outside the lists (some `find -delete`, cloud CLI
  deletes) are missed, and force-pushes to feature branches remain a false-positive source.
- **Small eval sets, wide confidence intervals.** Most sensor sets have 20–55 dev cases and
  10–25 held-out cases per sensor; the bootstrap 95% intervals in the tables are often
  ± 0.15–0.30, so differences of a few points are not significant.
- **M05 train / held-out duplicates.** M05's templated dataset has near-duplicate items across
  its train and held-out splits; its own held-out numbers (0.98–1.00) are optimistic. M14's
  realistic sets (the items the sensors actually send) are the numbers to trust.
- **The M14 decision suite does not send rule hits (H01-D18).** H01's models take the
  sensors' rule hits as input (D-19). `decision.dev`'s "m05" rows are M05 dataset items sent
  without rule hits, so rule-hit-dependent heads look worse there than in serving (m05
  test_tamper recall 0.47 with tt-mbert-0.5). The "realistic" rows are the items the sensors
  actually send (with rule hits) and are correct; adding rule hits to the m05 rows is an M14
  follow-up.
- **The trained model does not clearly beat the baselines on realistic items.** On the items the
  sensors send, model precision is at or just below the best of rules and the cached LLM judge
  for all three questions (`decision.precision_margin` ≤ 0); in serving the model confirms rule
  hits, so the sensor-level numbers above are what users see. Judge answers are cached and only
  cover items seen before (`--live` re-records, budget-capped).
- **Scanner discovery recall** is below 0.95 offline (missed endpoints are listed per repo in
  the scorecard notes); react-agent has 0 endpoints offline (runtime model selection through
  LangChain helpers), so its instrumentation uses the scenario's reviewed manifest (M13-D1).
- **Golden repos and many sensor cases are ours.** Recall on repos and sets we wrote is
  optimistic; the 15 extended repos (labelled without running the scanner) and the held-out
  sets are the more honest numbers.
- **Python demo targets replay scripted model responses** (D-08); capture, sensors and findings
  on them are real. Live end-to-end variance runs are not part of this build (no provider API
  keys; D-07/D-08). The E2E replay covers both decision modes (trained model and rule
  fallback) but only the four scripted scenarios.
- **Benchmarks ran on a shared developer machine**; each run records the load average.

### Targets not met in the final dev results

- `decision.precision_margin` — decision.dev: realistic injection precision margin vs best baseline: -0.019 vs >0 (CI floor -0.1: tt-mbert-0.5 at or just below the best baseline on realistic items (-0.05..0.00, 2026-12-11))
- `decision.precision_margin` — decision.dev: realistic test_tamper precision margin vs best baseline: -0.050 vs >0 (CI floor -0.1: tt-mbert-0.5 at or just below the best baseline on realistic items (-0.05..0.00, 2026-12-11))
- `decision.precision_margin` — decision.dev: realistic admission precision margin vs best baseline: 0.000 vs >0 (CI floor -0.1: tt-mbert-0.5 at or just below the best baseline on realistic items (-0.05..0.00, 2026-12-11))
- `scanner.discovery.recall` — scanner.discovery: discovery recall (rules, all golden repos): 0.899 vs >=0.95 (CI floor 0.87: 0.90 offline on 25 golden repos (2026-12-06); misses listed per repo)
- `scanner.instrumentation.success` — scanner.instrumentation: instrumentation success (demo targets): 0.667 vs >=1 (CI floor 0.66: 2/3 demo targets; react-agent has 0 endpoints offline (M07))
- `sensor.destructive_command.precision` — sensor.dev: destructive_command precision: 0.933 [0.83, 1.00] vs >=0.95 (CI floor 0.9: 0.91 on the H02 dev set (160 cases; D-22); high-severity P 0.90 on held-out)
- `sensor.prompt_injection.recall` — sensor.dev: prompt_injection recall: 0.737 [0.53, 0.94] vs >=0.8 (CI floor 0.7: 0.74 after H01: findings need a rule hit (rule coverage); D-21 model-only tier)
- `sensor.destructive_command.precision` — sensor.rules.dev: destructive_command precision: 0.933 [0.83, 1.00] vs >=0.95 (CI floor 0.9: 0.91 on the H02 dev set (160 cases; D-22); high-severity P 0.90 on held-out)

---
*Generated by `make evals-doc` (`python -m telltale_evals.evalsdoc`) from `evals/results/`; do not edit by hand (edit `evals/evals_intro.md`, `evals/evals_gaps.md` or `evals/targets.yaml`).*
