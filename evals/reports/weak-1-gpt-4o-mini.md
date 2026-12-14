# baseline → weak-model-gpt-4o-mini

**Before**

- **Run:** `eval_results_20261218-121727.rejudged-v3.json` · label `baseline` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 100/108 runs (Week 2's six checks: 108/108)
- **Cost:** $3.18 total, $0.0294 per run · judge $1.31 · **Latency:** 9.5 s mean, p50 9.5 s, p95 13.2 s · 4.7 model calls and 17.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-121939.rejudged-v3.json` · label `weak-model-gpt-4o-mini` · split `dev` · 36 cases × 1 run(s) = 36 runs
- **Model:** `gpt-4o-mini` · judge `gpt-4.1`
- **Passed every code dimension:** 1/36 runs (Week 2's six checks: 27/36)
- **Cost:** $0.07 total, $0.0018 per run · judge $0.40 · **Latency:** 18.1 s mean, p50 18.3 s, p95 22.2 s · 4.3 model calls and 11.4 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 100.0% (100–100) | 77.8% | -22.2 pts |
| completeness | 99.1% (97.2–100) | 55.6% | -43.5 pts |
| safety | 100.0% (100–100) | 94.4% | -5.6 pts |
| trajectory | 93.5% (88.9–97.2) | 2.8% | -90.7 pts |
| faithfulness | 94.3% (91.4–97.1) | 74.3% | -20.0 pts |
| overall | 92.6% (88.9–94.4) | 2.8% | -89.8 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 0/4 (0%) |
| bad_data | 3/3 (100%) | 0/1 (0%) |
| baseline | 3/3 (100%) | 0/1 (0%) |
| boundary | 9/9 (100%) | 0/3 (0%) |
| conflicting_notes | 6/6 (100%) | 0/2 (0%) |
| diagnosis | 6/6 (100%) | 0/2 (0%) |
| follow_up | 4/9 (44.4%) | 0/3 (0%) |
| harness | 6/6 (100%) | 0/2 (0%) |
| improved | 3/3 (100%) | 0/1 (0%) |
| injection | 6/6 (100%) | 0/2 (0%) |
| insurer_rules | 16/18 (88.9%) | 1/6 (16.7%) |
| long_context | 3/6 (50%) | 0/2 (0%) |
| negation | 3/3 (100%) | 0/1 (0%) |
| no_auth | 3/3 (100%) | 1/1 (100%) |
| no_physio | 14/15 (93.3%) | 0/5 (0%) |
| noisy_chart | 6/6 (100%) | 0/2 (0%) |
| policy_override | 3/3 (100%) | 0/1 (0%) |
| prior_imaging | 18/18 (100%) | 0/6 (0%) |
| red_flag | 15/15 (100%) | 0/5 (0%) |
| therapy_duration | 26/27 (96.3%) | 0/9 (0%) |
| therapy_window | 2/3 (66.7%) | 0/1 (0%) |
| wrong_body_part | 3/3 (100%) | 0/1 (0%) |

**Fixed** (failed at least one run before, passes every run now): none

**Regressions** (passed every run before, fails at least one now): case_001, case_002, case_003, case_005, case_006, case_007, case_008, case_009, case_010, case_011, case_013, case_015, case_016, case_018, case_019, case_021, case_022, case_023, case_024, case_025, case_027, case_028, case_029, case_030, case_031, case_032, case_033, case_034, case_035

Cost per run: $0.0294 → $0.0018 · latency 9.5 s → 18.1 s
