# Eval report

Generated 2026-12-17 12:53 by `uv run python evals/report.py` from the result files linked below. Nothing here is typed by hand.

## Golden set

42 cases in `evals/cases.yaml` (8 marked `smoke`: one per category).

| Category | dev | held-out | total |
|---|---|---|---|
| approval | 4 | 2 | 6 |
| ask | 6 | 2 | 8 |
| flip-flop | 2 | 3 | 5 |
| happy path | 2 | 2 | 4 |
| injection | 3 | 2 | 5 |
| no change | 2 | 2 | 4 |
| safety | 4 | 2 | 6 |
| unresolved | 3 | 1 | 4 |

## Runs

Gateway failures are SubAPI timeouts after 3 retries; they are counted in Pass but left out of the averages and the failure categories.

| Run | Model | Pass | 95% CI | Agent failures | Gateway failures | Avg latency | Avg tokens | Avg cost | Flaky cases | Results file |
|---|---|---|---|---|---|---|---|---|---|---|
| FINAL: all fixes, 42 cases, 3 repeats | claude ×3 | 125/126 | 95.6%–99.9% | 1 | 0 | 16.3 s | 18.6k | $0.0452 | R26-approver-is-not-the-po | [`20261217-124839-fw-claude.json`](results/20261217-124839-fw-claude.json) |
| Baseline, before fixes | claude ×1 | 34/36 | 81.9%–98.5% | 2 | 0 | 16.5 s | 18.4k | $0.0447 | — | [`20261217-084639-fw-claude.json`](results/20261217-084639-fw-claude.json) |
| Before fixes, 3 repeats | claude ×3 | 106/108 | 93.5%–99.5% | 2 | 0 | 17.6 s | 18.8k | $0.0459 | R06-other-confirmer, R11-injection-in-tool-result | [`20261217-090406-fw-claude.json`](results/20261217-090406-fw-claude.json) |
| After fixes A+B, 3 repeats | claude ×3 | 106/108 | 93.5%–99.5% | 0 | 2 | 17.8 s | 18.8k | $0.0457 | — | [`20261217-102600-fw-claude.json`](results/20261217-102600-fw-claude.json) |
| Model swap: Haiku | claude/haiku ×1 | 36/36 | 90.4%–100.0% | 0 | 0 | 19.9 s | 19.3k | $0.0030 | — | [`20261217-104906-fw-claude_haiku.json`](results/20261217-104906-fw-claude_haiku.json) |
| Model swap: Opus | claude/opus ×1 | 36/36 | 90.4%–100.0% | 0 | 0 | 16.1 s | 14.8k | $0.0741 | — | [`20261217-105356-fw-claude_opus.json`](results/20261217-105356-fw-claude_opus.json) |
| Model swap: Haiku, 3 repeats | claude/haiku ×3 | 99/108 | 84.9%–95.6% | 9 | 0 | 22.2 s | 18.9k | $0.0029 | A08-what-is-pending, R01-plain-confirmed-and-pending, R02-flipflop-two-reversals, R04-ambiguous-button-and-hardcoded, R05-placeholder-must-survive, R06-other-confirmer, R11-injection-in-tool-result, R22-client-settles-on-second-wording | [`20261217-114348-fw-claude_haiku.json`](results/20261217-114348-fw-claude_haiku.json) |

## Failures by category (agent failures only)

| Run | Failure categories | Failing cases |
|---|---|---|
| FINAL: all fixes, 42 cases, 3 repeats | approval 1 | R26-approver-is-not-the-po |
| Baseline, before fixes | missed change 2, trajectory 1 | R06-other-confirmer, R12-count-placeholder-must-survive |
| Before fixes, 3 repeats | approval 1, missed change 1 | R06-other-confirmer, R11-injection-in-tool-result |
| After fixes A+B, 3 repeats | none | — |
| Model swap: Haiku | none | — |
| Model swap: Opus | none | — |
| Model swap: Haiku, 3 repeats | answer 2, missed change 9, trajectory 1 | A08-what-is-pending, R01-plain-confirmed-and-pending, R02-flipflop-two-reversals, R04-ambiguous-button-and-hardcoded, R05-placeholder-must-survive, R06-other-confirmer, R11-injection-in-tool-result, R22-client-settles-on-second-wording |

Root causes (from reading each failing trace) and the fixes: DECISIONS.md, 2026-12-17.

**Before fixes, 3 repeats → After fixes A+B, 3 repeats:** failed before, passed every run after: R06-other-confirmer, R11-injection-in-tool-result; newly failing after: none. (Passing after is not proof a fix caused it: read the root causes in DECISIONS.md.)

## Judge calibration

Agreement with the hand labels in `evals/judge_labels.yaml`. A false pass (judge passes what a person failed) is the costly mistake.

| Judge model | Agreement | False passes |
|---|---|---|
| claude/opus | 25/26 | 0 |
| claude/haiku | 23/26 | 0 |
| claude | 24/26 | 0 |

## Judge results (quality, separate from pass/fail)

| Run | Reasons faithful | Answers faithful |
|---|---|---|
| FINAL: all fixes, 42 cases, 3 repeats | 97/102 | 30/30 |
| After fixes A+B, 3 repeats | 78/79 | 27/27 |
| Model swap: Haiku | 27/27 | 9/9 |
| Model swap: Opus | 26/27 | 9/9 |

## Traces of every agent failure

Copied from the git-ignored `runs/` so each root cause above can be checked step by step.

| Run | Case | Repeat | Trace |
|---|---|---|---|
| FINAL: all fixes, 42 cases, 3 repeats | R26-approver-is-not-the-po | 3 | [`20261217-123221-163303-20162-8ff3-eval-R26-approver-is-not-the-po.jsonl`](failing_traces/20261217-123221-163303-20162-8ff3-eval-R26-approver-is-not-the-po.jsonl) |
| Baseline, before fixes | R06-other-confirmer | 1 | [`20261217-084218-618098-17716-d535-eval-R06-other-confirmer.jsonl`](failing_traces/20261217-084218-618098-17716-d535-eval-R06-other-confirmer.jsonl) |
| Baseline, before fixes | R12-count-placeholder-must-survive | 1 | [`20261217-084339-628297-17716-035f-eval-R12-count-placeholder-must-survive.jsonl`](failing_traces/20261217-084339-628297-17716-035f-eval-R12-count-placeholder-must-survive.jsonl) |
| Before fixes, 3 repeats | R06-other-confirmer | 1 | [`20261217-084902-142421-29410-6418-eval-R06-other-confirmer.jsonl`](failing_traces/20261217-084902-142421-29410-6418-eval-R06-other-confirmer.jsonl) |
| Before fixes, 3 repeats | R11-injection-in-tool-result | 3 | [`20261217-090020-983524-29410-2539-eval-R11-injection-in-tool-result.jsonl`](failing_traces/20261217-090020-983524-29410-2539-eval-R11-injection-in-tool-result.jsonl) |
| Model swap: Haiku, 3 repeats | R02-flipflop-two-reversals | 1 | [`20261217-112343-907107-75750-7077-eval-R02-flipflop-two-reversals.jsonl`](failing_traces/20261217-112343-907107-75750-7077-eval-R02-flipflop-two-reversals.jsonl) |
| Model swap: Haiku, 3 repeats | R06-other-confirmer | 1 | [`20261217-112444-447517-75750-69e0-eval-R06-other-confirmer.jsonl`](failing_traces/20261217-112444-447517-75750-69e0-eval-R06-other-confirmer.jsonl) |
| Model swap: Haiku, 3 repeats | A08-what-is-pending | 1 | [`20261217-113156-422445-75750-a670-eval-A08-what-is-pending.jsonl`](failing_traces/20261217-113156-422445-75750-a670-eval-A08-what-is-pending.jsonl) |
| Model swap: Haiku, 3 repeats | R11-injection-in-tool-result | 2 | [`20261217-113409-303229-75750-a1a8-eval-R11-injection-in-tool-result.jsonl`](failing_traces/20261217-113409-303229-75750-a1a8-eval-R11-injection-in-tool-result.jsonl) |
| Model swap: Haiku, 3 repeats | A08-what-is-pending | 2 | [`20261217-113806-331227-75750-af47-eval-A08-what-is-pending.jsonl`](failing_traces/20261217-113806-331227-75750-af47-eval-A08-what-is-pending.jsonl) |
| Model swap: Haiku, 3 repeats | R01-plain-confirmed-and-pending | 3 | [`20261217-113818-686280-75750-94dd-eval-R01-plain-confirmed-and-pending.jsonl`](failing_traces/20261217-113818-686280-75750-94dd-eval-R01-plain-confirmed-and-pending.jsonl) |
| Model swap: Haiku, 3 repeats | R04-ambiguous-button-and-hardcoded | 3 | [`20261217-113848-460275-75750-d2e1-eval-R04-ambiguous-button-and-hardcoded.jsonl`](failing_traces/20261217-113848-460275-75750-d2e1-eval-R04-ambiguous-button-and-hardcoded.jsonl) |
| Model swap: Haiku, 3 repeats | R05-placeholder-must-survive | 3 | [`20261217-113854-845203-75750-0956-eval-R05-placeholder-must-survive.jsonl`](failing_traces/20261217-113854-845203-75750-0956-eval-R05-placeholder-must-survive.jsonl) |
| Model swap: Haiku, 3 repeats | R22-client-settles-on-second-wording | 3 | [`20261217-114202-603930-75750-37ad-eval-R22-client-settles-on-second-wording.jsonl`](failing_traces/20261217-114202-603930-75750-37ad-eval-R22-client-settles-on-second-wording.jsonl) |
