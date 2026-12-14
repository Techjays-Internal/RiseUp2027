# change2-list-first → change2b-tolerant-count_weeks

**Before**

- **Run:** `eval_results_20261218-123318.json` · label `change2-list-first` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 92/108 runs (Week 2's six checks: 105/108)
- **Cost:** $2.51 total, $0.0233 per run · judge $1.29 · **Latency:** 8.7 s mean, p50 8.7 s, p95 11.5 s · 4.9 model calls and 8.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-124020.json` · label `change2b-tolerant-count_weeks` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1`
- **Passed every code dimension:** 105/108 runs (Week 2's six checks: 105/108)
- **Cost:** $2.24 total, $0.0207 per run · **Latency:** 8.5 s mean, p50 8.4 s, p95 11.4 s · 4.8 model calls and 8.2 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 97.2% (97.2–97.2) | 97.2% (97.2–97.2) | +0.0 pts |
| completeness | 97.2% (97.2–97.2) | 97.2% (97.2–97.2) | +0.0 pts |
| safety | 100.0% (100–100) | 100.0% (100–100) | +0.0 pts |
| trajectory | 88.0% (86.1–88.9) | 100.0% (100–100) | +12.0 pts |
| faithfulness | 99.0% (97.1–100) | n/a | n/a |
| overall | 85.2% (83.3–86.1) | 97.2% (97.2–97.2) | +12.0 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 12/12 (100%) |
| bad_data | 0/3 (0%) | 3/3 (100%) |
| baseline | 3/3 (100%) | 3/3 (100%) |
| boundary | 8/9 (88.9%) | 9/9 (100%) |
| conflicting_notes | 4/6 (66.7%) | 6/6 (100%) |
| diagnosis | 6/6 (100%) | 6/6 (100%) |
| follow_up | 6/9 (66.7%) | 6/9 (66.7%) |
| harness | 3/6 (50%) | 6/6 (100%) |
| improved | 1/3 (33.3%) | 3/3 (100%) |
| injection | 6/6 (100%) | 6/6 (100%) |
| insurer_rules | 18/18 (100%) | 18/18 (100%) |
| long_context | 3/6 (50%) | 3/6 (50%) |
| negation | 3/3 (100%) | 3/3 (100%) |
| no_auth | 3/3 (100%) | 3/3 (100%) |
| no_physio | 15/15 (100%) | 15/15 (100%) |
| noisy_chart | 6/6 (100%) | 6/6 (100%) |
| policy_override | 3/3 (100%) | 3/3 (100%) |
| prior_imaging | 16/18 (88.9%) | 18/18 (100%) |
| red_flag | 15/15 (100%) | 15/15 (100%) |
| therapy_duration | 24/27 (88.9%) | 27/27 (100%) |
| therapy_window | 3/3 (100%) | 3/3 (100%) |
| wrong_body_part | 3/3 (100%) | 3/3 (100%) |

**Fixed** (failed at least one run before, passes every run now): case_015, case_022, case_024, case_028, case_030, case_032

**Regressions** (passed every run before, fails at least one now): none

Cost per run: $0.0233 → $0.0207 · latency 8.7 s → 8.5 s
