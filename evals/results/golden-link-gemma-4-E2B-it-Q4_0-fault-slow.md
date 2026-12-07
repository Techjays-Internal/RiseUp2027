# Linking agent golden set: gemma-4-E2B-it-Q4_0-fault-slow

2026-12-11 20:37 · 8 cases · model gemma-4-E2B-it-Q4_0.gguf (local, CPU) · load service fault: **slow**

**Pass: 8 of 8 (100%)**

| outcome | cases |
|---|---|
| pass | 8 |

| category | pass |
|---|---|
| number | 8 / 8 |

## Cost and latency per run

- latency: mean 35.4 s, median 39.2 s, p95 40.1 s
- model calls: mean 2.9; tokens: mean 2,745
- cost: $0 on the local model; at the old pipeline's API price it would be $0.00031 a run ($0.31 per 1,000 emails)

## Guards that fired

| guard | times |
|---|---|
| tool_unavailable | 14 |
| bad_arguments | 1 |

## Cases

| case | category | expected | got | outcome | note |
|---|---|---|---|---|---|
| num-trailer-open-not-closed | number | BS-1004201 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-po | number | BS-1004202 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-load-id | number | BS-1004210 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-pickup-no | number | BS-1004220 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-po-format | number | BS-1004211 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-trailer-hauler-sender | number | BS-1004280 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-trl-abbrev | number | BS-1004230 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
| num-subject-only | number | BS-1004270 | none | pass | The load service failed (the load service failed 3 times (timed out after 5 s)), so this e |
