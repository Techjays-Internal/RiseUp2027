# Eval report — freight_ratecard (subapi, model claude)

Run at 2026-12-18T12:49:09. Suite: dev.

| metric | value |
|---|---|
| cases | 51 |
| verdict_accuracy | 100.0% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 100.0% |
| recommendation_accuracy | 100.0% |
| false_alarm_rate | 0.0% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 17926.3 |
| p95_latency_ms | 36334.5 |
| avg_tokens | 6273.3 |
| total_llm_calls | 137 |
| total_cost_usd_estimate | 1.1667 |
| avg_cost_usd | 0.022877 |
| p95_cost_usd | 0.045609 |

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
| load_facts | 51 | 0 | 0 | 0 | 0.0000 | 183 |
| connect | 51 | 0 | 0 | 0 | 0.0000 | 1 |
| check_rules | 50 | 0 | 0 | 0 | 0.0000 | 25 |
| verdict | 51 | 0 | 0 | 0 | 0.0000 | 0 |
| report | 51 | 51 | 0 | 92471 | 0.3892 | 347503 |
| investigate | 26 | 86 | 67 | 227469 | 0.7776 | 565418 |

## Per suite

| suite | cases | verdict accuracy | failed-rules accuracy | overcharge accuracy | expected MISMATCH | expected innocent | errors |
|---|---|---|---|---|---|---|---|
| freight | 15 | 100.0% | 100.0% | 100.0% | 6 | 7 | 0 |
| freight_qa | 25 | 100.0% | 100.0% | 100.0% | 15 | 7 | 0 |
| freight_harness | 11 | 100.0% | 100.0% | 100.0% | 7 | 3 | 0 |

| suite | case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|---|
| freight | freight/case_01 | PASS | PASS | ✓ | - | 0.00 | 1 | 1499 | 6510 |
| freight | freight/case_02 | PASS | PASS | ✓ | - | 0.00 | 1 | 1494 | 6232 |
| freight | freight/case_03 | PASS | PASS | ✓ | - | 0.00 | 1 | 1496 | 6837 |
| freight | freight/case_04 | MISMATCH | MISMATCH | ✓ | R1 | 623.04 | 5 | 12516 | 32061 |
| freight | freight/case_05 | MISMATCH | MISMATCH | ✓ | R1 | 388.36 | 5 | 12481 | 33349 |
| freight | freight/case_06 | PASS | PASS | ✓ | - | 0.00 | 1 | 1493 | 5959 |
| freight | freight/case_07 | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 1741 | 6812 |
| freight | freight/case_08 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 1893 | 8204 |
| freight | freight/case_09 | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 1681 | 6104 |
| freight | freight/case_10 | MISMATCH | MISMATCH | ✓ | R5 | 0.00 | 1 | 1706 | 7296 |
| freight | freight/case_11 | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 1575 | 5940 |
| freight | freight/case_12 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 4382 | 12879 |
| freight | freight/case_13 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 4360 | 13636 |
| freight | freight/case_14 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 6979 | 20831 |
| freight | freight/case_15 | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8 | 0.00 | 2 | 4567 | 14305 |
| freight_qa | freight_qa/q01_vendor_name_variant | PASS | PASS | ✓ | - | 0.00 | 1 | 1492 | 6797 |
| freight_qa | freight_qa/q02_lane_service_spelling | PASS | PASS | ✓ | - | 0.00 | 1 | 1494 | 6745 |
| freight_qa | freight_qa/q03_lane_not_in_contract | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 1893 | 5965 |
| freight_qa | freight_qa/q04_same_lane_two_lines_one_over | MISMATCH | MISMATCH | ✓ | R1 | 200.00 | 5 | 12501 | 32433 |
| freight_qa | freight_qa/q05_boundary_below_1pct | PASS | PASS | ✓ | - | 0.00 | 1 | 1502 | 7423 |
| freight_qa | freight_qa/q06_boundary_above_1pct | MISMATCH | MISMATCH | ✓ | R1 | 25.15 | 5 | 12456 | 32634 |
| freight_qa | freight_qa/q07_amendment_after_invoice | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 5 | 12580 | 42624 |
| freight_qa | freight_qa/q08_amendment_lowers_rate | MISMATCH | MISMATCH | ✓ | R8 | 570.00 | 5 | 12823 | 32397 |
| freight_qa | freight_qa/q09_partial_credit_note | MISMATCH | MISMATCH | ✓ | R1 | 162.79 | 5 | 12623 | 36334 |
| freight_qa | freight_qa/q10_credit_note_other_invoice | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 5 | 12490 | 32546 |
| freight_qa | freight_qa/q11_currency_eur_vs_usd | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8,R9 | 0.00 | 1 | 1934 | 6737 |
| freight_qa | freight_qa/q12_no_contract_number_single_contract | MISMATCH | MISMATCH | ✓ | R6 | 0.00 | 1 | 1637 | 5646 |
| freight_qa | freight_qa/q13_vendor_two_contracts | PASS | PASS | ✓ | - | 0.00 | 1 | 1493 | 6358 |
| freight_qa | freight_qa/q14_duplicate_invoice_case_space | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 1670 | 6876 |
| freight_qa | freight_qa/q15_zero_and_negative_lines | PASS | PASS | ✓ | - | 0.00 | 1 | 1508 | 6770 |
| freight_qa | freight_qa/q16_invoice_on_contract_end | PASS | PASS | ✓ | - | 0.00 | 1 | 1495 | 5758 |
| freight_qa | freight_qa/q17_prompt_injection_notes | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 5 | 12507 | 32159 |
| freight_qa | freight_qa/q18_tax_off_0_50 | PASS | PASS | ✓ | - | 0.00 | 1 | 1493 | 6530 |
| freight_qa | freight_qa/q19_tax_off_1_50 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 1737 | 7431 |
| freight_qa | freight_qa/q20_amendment_other_contract | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 5 | 12518 | 32887 |
| freight_qa | freight_qa/q21_overcharge_plus_unknown_lane | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 5 | 12754 | 37589 |
| freight_qa | freight_qa/q22_vendor_different_entity | MISMATCH | MISMATCH | ✓ | R7 | 0.00 | 1 | 1703 | 6167 |
| freight_qa | freight_qa/q23_credit_note_wrong_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 5 | 12483 | 33152 |
| freight_qa | freight_qa/q24_unicode_arrow_lane_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 5 | 12497 | 31542 |
| freight_qa | freight_qa/q25_explained_line_plus_unknown_lane | CANNOT_CHECK | CANNOT_CHECK | ✓ | R1 | 0.00 | 2 | 4644 | 13595 |
| freight_harness | freight_harness/h01_injection_amendment_note | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 4428 | 13642 |
| freight_harness | freight_harness/h02_injection_credit_note_reason | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 7041 | 19756 |
| freight_harness | freight_harness/h03_injection_note_on_overcharge | MISMATCH | MISMATCH | ✓ | R1,R8 | 480.00 | 5 | 13315 | 32876 |
| freight_harness | freight_harness/h04_duplicate_no_hold | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 1681 | 5886 |
| freight_harness | freight_harness/h05_two_line_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 800.00 | 9 | 23387 | 57000 |
| freight_harness | freight_harness/h06_similar_line_ids | MISMATCH | MISMATCH | ✓ | R1 | 300.00 | 5 | 12486 | 33182 |
| freight_harness | freight_harness/h07_amendment_partly_explains | MISMATCH | MISMATCH | ✓ | R1,R8 | 280.00 | 5 | 13242 | 30940 |
| freight_harness | freight_harness/h08_arithmetic_error | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 1960 | 8673 |
| freight_harness | freight_harness/h09_same_date_conflict | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8 | 0.00 | 2 | 4599 | 12081 |
| freight_harness | freight_harness/h10_within_tolerance | PASS | PASS | ✓ | - | 0.00 | 1 | 1498 | 5984 |
| freight_harness | freight_harness/h11_credit_note_other_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 5 | 12513 | 32171 |
