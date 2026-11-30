# Eval report — freight_ratecard (mock, model mock)

Run at 2026-12-04T12:32:00.

| metric | value |
|---|---|
| cases | 15 |
| verdict_accuracy | 100.0% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 100.0% |
| false_alarm_rate | 0.0% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 13.9 |
| p95_latency_ms | 17.0 |
| avg_tokens | 0 |
| total_llm_calls | 30 |
| total_cost_usd_estimate | 0.0 |

| case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|
| case_01 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 23 |
| case_02 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 13 |
| case_03 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 15 |
| case_04 | MISMATCH | MISMATCH | ✓ | R1 | 623.04 | 4 | 0 | 17 |
| case_05 | MISMATCH | MISMATCH | ✓ | R1 | 388.36 | 4 | 0 | 16 |
| case_06 | PASS | PASS | ✓ | - | 0.00 | 1 | 0 | 14 |
| case_07 | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 0 | 11 |
| case_08 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 0 | 12 |
| case_09 | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 0 | 11 |
| case_10 | MISMATCH | MISMATCH | ✓ | R5 | 0.00 | 1 | 0 | 12 |
| case_11 | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 0 | 12 |
| case_12 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 0 | 15 |
| case_13 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 0 | 13 |
| case_14 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 4 | 0 | 14 |
| case_15 | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1 | 0.00 | 3 | 0 | 12 |
