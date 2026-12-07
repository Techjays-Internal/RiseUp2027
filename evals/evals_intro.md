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
