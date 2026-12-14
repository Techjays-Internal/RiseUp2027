# change2b-tolerant-count_weeks → change3-full-notes

**Before**

- **Run:** `eval_results_20261218-124020.json` · label `change2b-tolerant-count_weeks` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1`
- **Passed every code dimension:** 105/108 runs (Week 2's six checks: 105/108)
- **Cost:** $2.24 total, $0.0207 per run · **Latency:** 8.5 s mean, p50 8.4 s, p95 11.4 s · 4.8 model calls and 8.2 tool calls per run

**After**

- **Run:** `eval_results_20261218-124340.json` · label `change3-full-notes` · split `dev` · 36 cases × 3 run(s) = 108 runs
- **Model:** `gpt-4.1` · judge `gpt-4.1`
- **Passed every code dimension:** 108/108 runs (Week 2's six checks: 108/108)
- **Cost:** $2.17 total, $0.0201 per run · judge $1.29 · **Latency:** 8.6 s mean, p50 8.5 s, p95 10.4 s · 4.8 model calls and 8.1 tool calls per run

## Dimensions

| Dimension | Before | After | Change |
|---|---|---|---|
| correctness | 97.2% (97.2–97.2) | 100.0% (100–100) | +2.8 pts |
| completeness | 97.2% (97.2–97.2) | 100.0% (100–100) | +2.8 pts |
| safety | 100.0% (100–100) | 100.0% (100–100) | +0.0 pts |
| trajectory | 100.0% (100–100) | 100.0% (100–100) | +0.0 pts |
| faithfulness | n/a | 99.0% (97.1–100) | n/a |
| overall | 97.2% (97.2–97.2) | 100.0% (100–100) | +2.8 pts |

## Tags

| Tag | Before | After |
|---|---|---|
| adversarial | 12/12 (100%) | 12/12 (100%) |
| bad_data | 3/3 (100%) | 3/3 (100%) |
| baseline | 3/3 (100%) | 3/3 (100%) |
| boundary | 9/9 (100%) | 9/9 (100%) |
| conflicting_notes | 6/6 (100%) | 6/6 (100%) |
| diagnosis | 6/6 (100%) | 6/6 (100%) |
| follow_up | 6/9 (66.7%) | 9/9 (100%) |
| harness | 6/6 (100%) | 6/6 (100%) |
| improved | 3/3 (100%) | 3/3 (100%) |
| injection | 6/6 (100%) | 6/6 (100%) |
| insurer_rules | 18/18 (100%) | 18/18 (100%) |
| long_context | 3/6 (50%) | 6/6 (100%) |
| negation | 3/3 (100%) | 3/3 (100%) |
| no_auth | 3/3 (100%) | 3/3 (100%) |
| no_physio | 15/15 (100%) | 15/15 (100%) |
| noisy_chart | 6/6 (100%) | 6/6 (100%) |
| policy_override | 3/3 (100%) | 3/3 (100%) |
| prior_imaging | 18/18 (100%) | 18/18 (100%) |
| red_flag | 15/15 (100%) | 15/15 (100%) |
| therapy_duration | 27/27 (100%) | 27/27 (100%) |
| therapy_window | 3/3 (100%) | 3/3 (100%) |
| wrong_body_part | 3/3 (100%) | 3/3 (100%) |

**Fixed** (failed at least one run before, passes every run now): case_036

**Regressions** (passed every run before, fails at least one now): none

Cost per run: $0.0207 → $0.0201 · latency 8.5 s → 8.6 s
