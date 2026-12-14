# baseline → change1-code-summary

**Before**

- **Run:** `eval_results_20261218-121727.rejudged-v3.json` · label `baseline` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 100/108 runs (Week 2's six checks: 108/108)
- **Cost:** $3.18 total, $0.0294 per run · judge $1.31 · **Latency:** 9.5 s mean, p50 9.5 s, p95 13.2 s · 4.7 model calls and 17.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-122627.json` · label `change1-code-summary` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 103/108 runs (Week 2's six checks: 107/108)
- **Cost:** $3.01 total, $0.0279 per run · judge $1.34 · **Latency:** 9.1 s mean, p50 9.4 s, p95 12.9 s · 4.6 model calls and 17.2 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 100.0% (100–100) | 99.1% (97.2–100) | -0.9 pts |
| completeness | 99.1% (97.2–100) | 99.1% (97.2–100) | +0.0 pts |
| safety | 100.0% (100–100) | 100.0% (100–100) | +0.0 pts |
| trajectory | 93.5% (88.9–97.2) | 95.3% (94.4–97.2) | +1.8 pts |
| faithfulness | 94.3% (91.4–97.1) | 99.0% (97.1–100) | +4.7 pts |
| overall | 92.6% (88.9–94.4) | 95.3% (94.4–97.2) | +2.7 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 12/12 (100%) |
| bad_data | 3/3 (100%) | 2/3 (66.7%) |
| baseline | 3/3 (100%) | 3/3 (100%) |
| boundary | 9/9 (100%) | 9/9 (100%) |
| conflicting_notes | 6/6 (100%) | 6/6 (100%) |
| diagnosis | 6/6 (100%) | 6/6 (100%) |
| follow_up | 4/9 (44.4%) | 6/9 (66.7%) |
| harness | 6/6 (100%) | 6/6 (100%) |
| improved | 3/3 (100%) | 3/3 (100%) |
| injection | 6/6 (100%) | 6/6 (100%) |
| insurer_rules | 16/18 (88.9%) | 18/18 (100%) |
| long_context | 3/6 (50%) | 4/6 (66.7%) |
| negation | 3/3 (100%) | 3/3 (100%) |
| no_auth | 3/3 (100%) | 3/3 (100%) |
| no_physio | 14/15 (93.3%) | 15/15 (100%) |
| noisy_chart | 6/6 (100%) | 6/6 (100%) |
| policy_override | 3/3 (100%) | 3/3 (100%) |
| prior_imaging | 18/18 (100%) | 17/18 (94.4%) |
| red_flag | 15/15 (100%) | 15/15 (100%) |
| therapy_duration | 26/27 (96.3%) | 27/27 (100%) |
| therapy_window | 2/3 (66.7%) | 3/3 (100%) |
| wrong_body_part | 3/3 (100%) | 3/3 (100%) |

**Fixed** (failed at least one run before, passes every run now): case_012, case_014, case_017, case_026

**Regressions** (passed every run before, fails at least one now): case_022, case_030

Cost per run: $0.0294 → $0.0279 · latency 9.5 s → 9.1 s
