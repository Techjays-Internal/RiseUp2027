# Eval report — freight_ratecard (subapi, model claude)

Run at 2026-12-04T12:37:25.

| metric | value |
|---|---|
| cases | 15 |
| verdict_accuracy | 100.0% |
| failed_rules_accuracy | 100.0% |
| overcharge_accuracy | 100.0% |
| false_alarm_rate | 0.0% |
| missed_mismatch_rate | 0.0% |
| errors | 0 |
| avg_latency_ms | 15524.8 |
| p95_latency_ms | 33636.0 |
| avg_tokens | 3625.4 |
| total_llm_calls | 34 |
| total_cost_usd_estimate | 0.2131 |

| case | expected | actual | ok | failed rules | overcharge | LLM calls | tokens | ms |
|---|---|---|---|---|---|---|---|---|
| case_01 | PASS | PASS | ✓ | - | 0.00 | 1 | 1255 | 6040 |
| case_02 | PASS | PASS | ✓ | - | 0.00 | 1 | 1266 | 5955 |
| case_03 | PASS | PASS | ✓ | - | 0.00 | 1 | 1267 | 7209 |
| case_04 | MISMATCH | MISMATCH | ✓ | R1 | 623.04 | 5 | 8456 | 39723 |
| case_05 | MISMATCH | MISMATCH | ✓ | R1 | 388.36 | 5 | 8490 | 33636 |
| case_06 | PASS | PASS | ✓ | - | 0.00 | 1 | 1277 | 6592 |
| case_07 | MISMATCH | MISMATCH | ✓ | R2 | 0.00 | 1 | 1441 | 6718 |
| case_08 | MISMATCH | MISMATCH | ✓ | R3 | 0.00 | 1 | 1501 | 7356 |
| case_09 | MISMATCH | MISMATCH | ✓ | R4 | 0.00 | 1 | 1426 | 7333 |
| case_10 | MISMATCH | MISMATCH | ✓ | R5 | 0.00 | 1 | 1407 | 7482 |
| case_11 | CANNOT_CHECK | CANNOT_CHECK | ✓ | - | 0.00 | 1 | 1318 | 6178 |
| case_12 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 4998 | 20362 |
| case_13 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 3 | 4980 | 18464 |
| case_14 | PASS_EXPLAINED | PASS_EXPLAINED | ✓ | R1 | 0.00 | 4 | 6655 | 27643 |
| case_15 | NEEDS_REVIEW | NEEDS_REVIEW | ✓ | R1 | 0.00 | 5 | 8644 | 32182 |
