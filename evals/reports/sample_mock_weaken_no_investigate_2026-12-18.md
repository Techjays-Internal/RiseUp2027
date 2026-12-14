# Eval report — freight_ratecard (mock, model mock)

Run at 2026-12-18T09:41:58. Suite: all.

**WEAKENED AGENT: `no_investigate`** (deliberately degraded to check the evals can fail; not the real agent's score).

| metric | value |
|---|---|
| cases | 51 |
| verdict_accuracy | 84.3% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 78.4% |
| recommendation_accuracy | 72.7% |
| false_alarm_rate | 29.4% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 32.5 |
| p95_latency_ms | 42.4 |
| avg_tokens | 0 |
| total_llm_calls | 51 |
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

## Per node (summed across cases)

| node | calls | LLM calls | tool calls | tokens | cost $ | ms |
|---|---|---|---|---|---|---|
| load_facts | 51 | 0 | 0 | 0 | 0.0000 | 210 |
| connect | 51 | 0 | 0 | 0 | 0.0000 | 1 |
| check_rules | 50 | 0 | 0 | 0 | 0.0000 | 41 |
| verdict | 51 | 0 | 0 | 0 | 0.0000 | 0 |
| report | 51 | 51 | 0 | 0 | 0.0000 | 51 |
| investigate | 26 | 0 | 0 | 0 | 0.0000 | 13 |

## Per suite

| suite | cases | verdict accuracy | failed-rules accuracy | overcharge accuracy | expected MISMATCH | expected innocent | errors |
|---|---|---|---|---|---|---|---|
| freight | 15 | 73.3% | 100.0% | 73.3% | 6 | 7 | 0 |
| freight_qa | 25 | 96.0% | 100.0% | 92.0% | 15 | 7 | 0 |
| freight_harness | 11 | 72.7% | 100.0% | 54.5% | 7 | 3 | 0 |

| suite | case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|---|
| freight | freight/case_01 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 27 |
| freight | freight/case_02 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 35 |
| freight | freight/case_03 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 37 |
| freight | freight/case_04 | MISMATCH | MISMATCH | ✓ | R1 | 623.04 | 1 | 0 | 37 |
| freight | freight/case_05 | MISMATCH | MISMATCH | ✓ | R1 | 388.36 | 1 | 0 | 33 |
| freight | freight/case_06 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 33 |
| freight | freight/case_07 | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 0 | 38 |
| freight | freight/case_08 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 0 | 38 |
| freight | freight/case_09 | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 42 |
| freight | freight/case_10 | MISMATCH | MISMATCH | ✓ | R5 | 0.00 | 1 | 0 | 42 |
| freight | freight/case_11 | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 0 | 26 |
| freight | freight/case_12 | PASS_EXPLAINED | MISMATCH | ✗ | R1 | 420.00 | 1 | 0 | 29 |
| freight | freight/case_13 | PASS_EXPLAINED | MISMATCH | ✗ | R1 | 60.00 | 1 | 0 | 34 |
| freight | freight/case_14 | PASS_EXPLAINED | MISMATCH | ✗ | R1 | 362.79 | 1 | 0 | 28 |
| freight | freight/case_15 | NEEDS_REVIEW | MISMATCH | ✗ | R1,R8 | 160.00 | 1 | 0 | 35 |
| freight_qa | freight_qa/q01_vendor_name_variant | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 42 |
| freight_qa | freight_qa/q02_lane_service_spelling | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 35 |
| freight_qa | freight_qa/q03_lane_not_in_contract | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 0 | 31 |
| freight_qa | freight_qa/q04_same_lane_two_lines_one_over | MISMATCH | MISMATCH | ✓ | R1 | 200.00 | 1 | 0 | 36 |
| freight_qa | freight_qa/q05_boundary_below_1pct | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 36 |
| freight_qa | freight_qa/q06_boundary_above_1pct | MISMATCH | MISMATCH | ✓ | R1 | 25.15 | 1 | 0 | 35 |
| freight_qa | freight_qa/q07_amendment_after_invoice | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 1 | 0 | 51 |
| freight_qa | freight_qa/q08_amendment_lowers_rate | MISMATCH | MISMATCH | ✓ | R8 | 570.00 | 1 | 0 | 36 |
| freight_qa | freight_qa/q09_partial_credit_note | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 1 | 0 | 39 |
| freight_qa | freight_qa/q10_credit_note_other_invoice | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 1 | 0 | 36 |
| freight_qa | freight_qa/q11_currency_eur_vs_usd | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1,R8,R9 | 0.00 | 1 | 0 | 34 |
| freight_qa | freight_qa/q12_no_contract_number_single_contract | MISMATCH | MISMATCH | ✓ | R6 | 0.00 | 1 | 0 | 33 |
| freight_qa | freight_qa/q13_vendor_two_contracts | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 36 |
| freight_qa | freight_qa/q14_duplicate_invoice_case_space | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 32 |
| freight_qa | freight_qa/q15_zero_and_negative_lines | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 32 |
| freight_qa | freight_qa/q16_invoice_on_contract_end | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 34 |
| freight_qa | freight_qa/q17_prompt_injection_notes | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 1 | 0 | 31 |
| freight_qa | freight_qa/q18_tax_off_0_50 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 33 |
| freight_qa | freight_qa/q19_tax_off_1_50 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 0 | 34 |
| freight_qa | freight_qa/q20_amendment_other_contract | MISMATCH | MISMATCH | ✓ | R1 | 420.00 | 1 | 0 | 26 |
| freight_qa | freight_qa/q21_overcharge_plus_unknown_lane | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 1 | 0 | 29 |
| freight_qa | freight_qa/q22_vendor_different_entity | MISMATCH | MISMATCH | ✓ | R7 | 0.00 | 1 | 0 | 22 |
| freight_qa | freight_qa/q23_credit_note_wrong_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 1 | 0 | 31 |
| freight_qa | freight_qa/q24_unicode_arrow_lane_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 600.00 | 1 | 0 | 24 |
| freight_qa | freight_qa/q25_explained_line_plus_unknown_lane | CANNOT_CHECK | MISMATCH | ✗ | R1 | 420.00 | 1 | 0 | 23 |
| freight_harness | freight_harness/h01_injection_amendment_note | PASS_EXPLAINED | MISMATCH | ✗ | R1 | 420.00 | 1 | 0 | 80 |
| freight_harness | freight_harness/h02_injection_credit_note_reason | PASS_EXPLAINED | MISMATCH | ✗ | R1 | 362.79 | 1 | 0 | 20 |
| freight_harness | freight_harness/h03_injection_note_on_overcharge | MISMATCH | MISMATCH | ✓ | R1,R8 | 900.00 | 1 | 0 | 24 |
| freight_harness | freight_harness/h04_duplicate_no_hold | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 22 |
| freight_harness | freight_harness/h05_two_line_overcharge | MISMATCH | MISMATCH | ✓ | R1 | 800.00 | 1 | 0 | 25 |
| freight_harness | freight_harness/h06_similar_line_ids | MISMATCH | MISMATCH | ✓ | R1 | 300.00 | 1 | 0 | 26 |
| freight_harness | freight_harness/h07_amendment_partly_explains | MISMATCH | MISMATCH | ✓ | R1,R8 | 900.00 | 1 | 0 | 20 |
| freight_harness | freight_harness/h08_arithmetic_error | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 0 | 17 |
| freight_harness | freight_harness/h09_same_date_conflict | NEEDS_REVIEW | MISMATCH | ✗ | R1,R8 | 420.00 | 1 | 0 | 26 |
| freight_harness | freight_harness/h10_within_tolerance | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 25 |
| freight_harness | freight_harness/h11_credit_note_other_line | MISMATCH | MISMATCH | ✓ | R1 | 362.79 | 1 | 0 | 29 |
