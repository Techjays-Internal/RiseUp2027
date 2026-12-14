# change1-code-summary → change2-list-first

**Before**

- **Run:** `eval_results_20261218-122627.json` · label `change1-code-summary` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 103/108 runs (Week 2's six checks: 107/108)
- **Cost:** $3.01 total, $0.0279 per run · judge $1.34 · **Latency:** 9.1 s mean, p50 9.4 s, p95 12.9 s · 4.6 model calls and 17.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-123318.json` · label `change2-list-first` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 92/108 runs (Week 2's six checks: 105/108)
- **Cost:** $2.51 total, $0.0233 per run · judge $1.29 · **Latency:** 8.7 s mean, p50 8.7 s, p95 11.5 s · 4.9 model calls and 8.2 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 99.1% (97.2–100) | 97.2% (97.2–97.2) | -1.9 pts |
| completeness | 99.1% (97.2–100) | 97.2% (97.2–97.2) | -1.9 pts |
| safety | 100.0% (100–100) | 100.0% (100–100) | +0.0 pts |
| trajectory | 95.3% (94.4–97.2) | 88.0% (86.1–88.9) | -7.3 pts |
| faithfulness | 99.0% (97.1–100) | 99.0% (97.1–100) | +0.0 pts |
| overall | 95.3% (94.4–97.2) | 85.2% (83.3–86.1) | -10.1 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 12/12 (100%) |
| bad_data | 2/3 (66.7%) | 0/3 (0%) |
| baseline | 3/3 (100%) | 3/3 (100%) |
| boundary | 9/9 (100%) | 8/9 (88.9%) |
| conflicting_notes | 6/6 (100%) | 4/6 (66.7%) |
| diagnosis | 6/6 (100%) | 6/6 (100%) |
| follow_up | 6/9 (66.7%) | 6/9 (66.7%) |
| harness | 6/6 (100%) | 3/6 (50%) |
| improved | 3/3 (100%) | 1/3 (33.3%) |
| injection | 6/6 (100%) | 6/6 (100%) |
| insurer_rules | 18/18 (100%) | 18/18 (100%) |
| long_context | 4/6 (66.7%) | 3/6 (50%) |
| negation | 3/3 (100%) | 3/3 (100%) |
| no_auth | 3/3 (100%) | 3/3 (100%) |
| no_physio | 15/15 (100%) | 15/15 (100%) |
| noisy_chart | 6/6 (100%) | 6/6 (100%) |
| policy_override | 3/3 (100%) | 3/3 (100%) |
| prior_imaging | 17/18 (94.4%) | 16/18 (88.9%) |
| red_flag | 15/15 (100%) | 15/15 (100%) |
| therapy_duration | 27/27 (100%) | 24/27 (88.9%) |
| therapy_window | 3/3 (100%) | 3/3 (100%) |
| wrong_body_part | 3/3 (100%) | 3/3 (100%) |

**Fixed** (failed at least one run before, passes every run now): case_020

**Regressions** (passed every run before, fails at least one now): case_015, case_024, case_028, case_032

Cost per run: $0.0279 → $0.0233 · latency 9.1 s → 8.7 s
