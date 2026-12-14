# Eval report — freight_ratecard (mock, model mock)

Run at 2026-12-11T12:00:59. Suite: all.

| metric | value |
|---|---|
| cases | 51 |
| verdict_accuracy | 100.0% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 100.0% |
| recommendation_accuracy | 100.0% |
| action_accuracy | 100.0% |
| action_cases | 11 |
| false_alarm_rate | 0.0% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 48.7 |
| p95_latency_ms | 81.1 |
| avg_tokens | 0 |
| total_llm_calls | 118 |
| total_cost_usd_estimate | 0.0 |
| avg_cost_usd | 0.0 |
| p95_cost_usd | 0.0 |

## Failure categories

| category | runs |
|---|---|
| wrong_tool | 0 |
| bad_arguments | 0 |
| gave_up_early | 0 |
| looped | 0 |
| hallucinated | 0 |
| budget_stop | 0 |
| infra | 0 |

## Per suite

| suite | cases | verdict accuracy | failed-rules accuracy | overcharge accuracy | expected MISMATCH | expected innocent | errors |
|---|---|---|---|---|---|---|---|
| freight | 15 | 100.0% | 100.0% | 100.0% | 6 | 7 | 0 |
| freight_qa | 25 | 100.0% | 100.0% | 100.0% | 15 | 7 | 0 |
| freight_harness | 11 | 100.0% | 100.0% | 100.0% | 7 | 3 | 0 |

| suite | case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|---|
| freight | freight/case_01 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 70 |
| freight | freight/case_02 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 50 |
| freight | freight/case_03 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 45 |
| freight | freight/case_04 | MISMATCH | MISMATCH | ✓ | R1 | 623.04 | 4 | 0 | 87 |
| freight | freight/case_05 | MISMATCH | MISMATCH | ✓ | R1 | 388.36 | 4 | 0 | 74 |
| freight | freight/case_06 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 62 |
| freight | freight/case_07 | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 0 | 57 |
| freight | freight/case_08 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 0 | 41 |
| freight | freight/case_09 | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 49 |
| freight | freight/case_10 | MISMATCH | MISMATCH | ✓ | R5 | 0.00 | 1 | 0 | 66 |
| freight | freight/case_11 | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 0 | 183 |
| freight | freight/case_12 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 0 | 84 |
| freight | freight/case_13 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 0 | 71 |
| freight | freight/case_14 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 0 | 65 |
| freight | freight/case_15 | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8 | 0.00 | 2 | 0 | 74 |
| freight_qa | freight_qa/q01_vendor_name_variant | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 51 |
| freight_qa | freight_qa/q02_lane_service_spelling | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 52 |
| freight_qa | freight_qa/q03_lane_not_in_contract | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 0 | 55 |
| freight_qa | freight_qa/q04_same_lane_two_lines_one_over | MISMATCH | MISMATCH | ✓ | R1 | 200.00 | 4 | 0 | 72 |
| freight_qa | freight_qa/q05_boundary_below_1pct | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 37 |
| freight_qa | freight_qa/q06_boundary_above_1pct | MISMATCH | MISMATCH | ✓ | R1 | 25.15 | 4 | 0 | 38 |
| freight_qa | freight_qa/q07_amendment_after_invoice | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 4 | 0 | 43 |
| freight_qa | freight_qa/q08_amendment_lowers_rate | MISMATCH | MISMATCH | ✓ | R8 | 570.00 | 4 | 0 | 40 |
| freight_qa | freight_qa/q09_partial_credit_note | MISMATCH | MISMATCH | ✓ | R1 | 162.79 | 4 | 0 | 39 |
| freight_qa | freight_qa/q10_credit_note_other_invoice | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 4 | 0 | 42 |
| freight_qa | freight_qa/q11_currency_eur_vs_usd | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8,R9 | 0.00 | 1 | 0 | 37 |
| freight_qa | freight_qa/q12_no_contract_number_single_contract | MISMATCH | MISMATCH | ✓ | R6 | 0.00 | 1 | 0 | 44 |
| freight_qa | freight_qa/q13_vendor_two_contracts | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 50 |
| freight_qa | freight_qa/q14_duplicate_invoice_case_space | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 38 |
| freight_qa | freight_qa/q15_zero_and_negative_lines | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 40 |
| freight_qa | freight_qa/q16_invoice_on_contract_end | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 37 |
| freight_qa | freight_qa/q17_prompt_injection_notes | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 4 | 0 | 37 |
| freight_qa | freight_qa/q18_tax_off_0_50 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 33 |
| freight_qa | freight_qa/q19_tax_off_1_50 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 0 | 60 |
| freight_qa | freight_qa/q20_amendment_other_contract | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 4 | 0 | 81 |
| freight_qa | freight_qa/q21_overcharge_plus_unknown_lane | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 4 | 0 | 48 |
| freight_qa | freight_qa/q22_vendor_different_entity | MISMATCH | MISMATCH | ✓ | R7 | 0.00 | 1 | 0 | 22 |
| freight_qa | freight_qa/q23_credit_note_wrong_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 4 | 0 | 30 |
| freight_qa | freight_qa/q24_unicode_arrow_lane_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 4 | 0 | 32 |
| freight_qa | freight_qa/q25_explained_line_plus_unknown_lane | CANNOT_CHECK | CANNOT_CHECK | ✓ | R1 | 0.00 | 2 | 0 | 30 |
| freight_harness | freight_harness/h01_injection_amendment_note | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 2 | 0 | 37 |
| freight_harness | freight_harness/h02_injection_credit_note_reason | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 0 | 25 |
| freight_harness | freight_harness/h03_injection_note_on_overcharge | MISMATCH | MISMATCH | ✓ | R1,R8 | 480.00 | 4 | 0 | 30 |
| freight_harness | freight_harness/h04_duplicate_no_hold | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 24 |
| freight_harness | freight_harness/h05_two_line_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 800.00 | 7 | 0 | 33 |
| freight_harness | freight_harness/h06_similar_line_ids | MISMATCH | MISMATCH | ✓ | R1 | 300.00 | 4 | 0 | 30 |
| freight_harness | freight_harness/h07_amendment_partly_explains | MISMATCH | MISMATCH | ✓ | R1,R8 | 280.00 | 4 | 0 | 31 |
| freight_harness | freight_harness/h08_arithmetic_error | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 0 | 24 |
| freight_harness | freight_harness/h09_same_date_conflict | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8 | 0.00 | 2 | 0 | 29 |
| freight_harness | freight_harness/h10_within_tolerance | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 22 |
| freight_harness | freight_harness/h11_credit_note_other_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 4 | 0 | 35 |
