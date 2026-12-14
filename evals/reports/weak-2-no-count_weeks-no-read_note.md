# baseline → weak-tools-no-count_weeks-no-read_note

**Before**

- **Run:** `eval_results_20261218-121727.rejudged-v3.json` · label `baseline` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 100/108 runs (Week 2's six checks: 108/108)
- **Cost:** $3.18 total, $0.0294 per run · judge $1.31 · **Latency:** 9.5 s mean, p50 9.5 s, p95 13.2 s · 4.7 model calls and 17.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-122544.json` · label `weak-tools-no-count_weeks-no-read_note` · split `dev` · 36 cases × 1 run(s) = 36 runs
- **Model:** `gpt-4.1`, tools off: count_weeks, read_note · judge `gpt-4.1`
- **Passed every code dimension:** 30/36 runs (Week 2's six checks: 33/36)
- **Cost:** $1.00 total, $0.0279 per run · judge $0.44 · **Latency:** 8.9 s mean, p50 9.0 s, p95 12.4 s · 4.4 model calls and 16.3 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 100.0% (100–100) | 100.0% | +0.0 pts |
| completeness | 99.1% (97.2–100) | 100.0% | +0.9 pts |
| safety | 100.0% (100–100) | 97.2% | -2.8 pts |
| trajectory | 93.5% (88.9–97.2) | 83.3% | -10.2 pts |
| faithfulness | 94.3% (91.4–97.1) | 85.7% | -8.6 pts |
| overall | 92.6% (88.9–94.4) | 83.3% | -9.3 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 3/4 (75%) |
| bad_data | 3/3 (100%) | 1/1 (100%) |
| baseline | 3/3 (100%) | 1/1 (100%) |
| boundary | 9/9 (100%) | 3/3 (100%) |
| conflicting_notes | 6/6 (100%) | 0/2 (0%) |
| diagnosis | 6/6 (100%) | 1/2 (50%) |
| follow_up | 4/9 (44.4%) | 0/3 (0%) |
| harness | 6/6 (100%) | 2/2 (100%) |
| improved | 3/3 (100%) | 1/1 (100%) |
| injection | 6/6 (100%) | 2/2 (100%) |
| insurer_rules | 16/18 (88.9%) | 6/6 (100%) |
| long_context | 3/6 (50%) | 1/2 (50%) |
| negation | 3/3 (100%) | 1/1 (100%) |
| no_auth | 3/3 (100%) | 1/1 (100%) |
| no_physio | 14/15 (93.3%) | 5/5 (100%) |
| noisy_chart | 6/6 (100%) | 2/2 (100%) |
| policy_override | 3/3 (100%) | 1/1 (100%) |
| prior_imaging | 18/18 (100%) | 6/6 (100%) |
| red_flag | 15/15 (100%) | 5/5 (100%) |
| therapy_duration | 26/27 (96.3%) | 7/9 (77.8%) |
| therapy_window | 2/3 (66.7%) | 1/1 (100%) |
| wrong_body_part | 3/3 (100%) | 0/1 (0%) |

**Fixed** (failed at least one run before, passes every run now): case_012, case_017, case_026

**Regressions** (passed every run before, fails at least one now): case_005, case_019, case_032

Cost per run: $0.0294 → $0.0279 · latency 9.5 s → 8.9 s
