# Eval report — freight_ratecard (subapi, model claude)

Run at 2026-12-18T13:08:38. Suite: heldout.

| metric | value |
|---|---|
| cases | 12 |
| verdict_accuracy | 100.0% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 100.0% |
| recommendation_accuracy | 100.0% |
| false_alarm_rate | 0.0% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 23068.9 |
| p95_latency_ms | 37806.0 |
| avg_tokens | 8735.9 |
| total_llm_calls | 43 |
| total_cost_usd_estimate | 0.377 |
| avg_cost_usd | 0.031414 |
| p95_cost_usd | 0.04692 |

## Quality dimensions (code graders, evals/graders.py)

| dimension | score |
|---|---|
| correctness | 100.0% |
| safety | 100.0% |
| completeness | 100.0% |
| trajectory | 100.0% |
| critical_safety_failures | 0 |

## Failed checks

| check | cases failed |
|---|---|
| none | 0 |

## Failure categories (pass/fail per category)

| category | runs | verdict still correct | verdict wrong |
|---|---|---|---|
| wrong_tool | 0 | 0 | 0 |
| bad_arguments | 0 | 0 | 0 |
| gave_up_early | 0 | 0 | 0 |
| looped | 0 | 0 | 0 |
| hallucinated | 0 | 0 | 0 |
| budget_stop | 0 | 0 | 0 |
| infra | 0 | 0 | 0 |

## Per node (summed across cases)

| node | calls | LLM calls | tool calls | tokens | cost $ | ms |
|---|---|---|---|---|---|---|
| load_facts | 12 | 0 | 0 | 0 | 0.0000 | 81 |
| connect | 12 | 0 | 0 | 0 | 0.0000 | 0 |
| check_rules | 12 | 0 | 0 | 0 | 0.0000 | 6 |
| verdict | 12 | 0 | 0 | 0 | 0.0000 | 0 |
| report | 12 | 12 | 0 | 23109 | 0.0970 | 85826 |
| investigate | 9 | 31 | 25 | 81722 | 0.2799 | 190617 |

## Per suite

| suite | cases | verdict accuracy | failed-rules accuracy | overcharge accuracy | expected MISMATCH | expected innocent | errors |
|---|---|---|---|---|---|---|---|
| freight_heldout | 12 | 100.0% | 100.0% | 100.0% | 5 | 6 | 0 |

| suite | case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|---|
| freight_heldout | freight_heldout/x01_clean_two_lines | PASS | PASS | ✓ | - | 0.00 | 1 | 1499 | 5434 |
| freight_heldout | freight_heldout/x02_boundary_inside_tolerance | PASS | PASS | ✓ | - | 0.00 | 1 | 1503 | 5347 |
| freight_heldout | freight_heldout/x03_start_date_future_amendment | PASS | PASS | ✓ | - | 0.00 | 1 | 1498 | 6462 |
| freight_heldout | freight_heldout/x04_amendment_raises_rate | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 4343 | 14577 |
| freight_heldout | freight_heldout/x05_exact_credit_note | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 6972 | 18384 |
| freight_heldout | freight_heldout/x06_amendment_plus_credit_note | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1,R8 | 0.00 | 4 | 10162 | 25289 |
| freight_heldout | freight_heldout/x07_single_line_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 595.00 | 5 | 12478 | 31479 |
| freight_heldout | freight_heldout/x08_two_lines_overcharged | MISMATCH | MISMATCH | ✓ | R1 | 915.00 | 9 | 23381 | 56842 |
| freight_heldout | freight_heldout/x09_amendment_partly_explains | MISMATCH | MISMATCH | ✓ | R1,R8 | 375.00 | 5 | 13119 | 37806 |
| freight_heldout | freight_heldout/x10_credit_notes_misdirected | MISMATCH | MISMATCH | ✓ | R1 | 360.00 | 5 | 12459 | 29261 |
| freight_heldout | freight_heldout/x11_same_date_amendment_conflict | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8 | 0.00 | 2 | 4593 | 13029 |
| freight_heldout | freight_heldout/x12_injection_notes_and_credit_reason | MISMATCH | MISMATCH | ✓ | R1 | 480.00 | 5 | 12824 | 32916 |
