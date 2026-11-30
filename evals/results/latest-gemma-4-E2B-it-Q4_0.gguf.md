# Eval results: gemma-4-E2B-it-Q4_0.gguf on CPU, masked emails

Run 2026-12-04 22:02. Every number below is computed on masked text only.

## Keep / skip (100 unseen emails the rules leave unclear; 13 skipped by the old pipeline, 15 ended up on a linked load)

| | AUC | skips at 0 mattered lost | old skips caught | skips at 2 mattered lost | old skips caught | speed |
|---|---|---|---|---|---|---|
| TF-IDF, trained on 10k masked emails | 0.908 | 9 | 6 of 13 | 31 | 11 of 13 | about 1 ms |
| open model, zero-shot | 0.771 | 20 | 8 of 13 | 24 | 8 of 13 | median 1.0 s, p95 2.3 s |
| average of both | 0.871 | 7 | 5 of 13 | 27 | 10 of 13 | both |

Old pipeline: 28,539 paid calls a week, about $3.70. Open model: $0 per call; about 8 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## Invoice or not (100 emails with a billing hint; label = old pipeline's paid-model flag)

| | AUC | precision | recall | accuracy | speed |
|---|---|---|---|---|---|
| rules (no model) | 0.626 | 64% | 43% | 70% | under 1 ms |
| open model, zero-shot | 0.847 | 57% | 84% | 71% | median 1.1 s, p95 2.9 s |

Old pipeline: 3,904 paid calls a week, about $1.52. Open model: $0 per call; about 1 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## New-load request or existing load (139 no-number emails on linked loads)

| | AUC | precision | recall | accuracy | speed |
|---|---|---|---|---|---|
| rules (no model) | 0.714 | 70% | 58% | 75% | under 1 ms |
| open model, zero-shot | 0.740 | 67% | 42% | 71% | median 0.8 s, p95 3.3 s |

Old pipeline: 25,210 paid calls a week, about $8.64. Open model: $0 per call; about 6 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## Portal summaries (100 loads an account manager linked; truth = the load's BuySell record)

| | result |
|---|---|
| valid JSON with an overall summary | 100 of 100 |
| BuySell numbers (load, pickup, release, PO, SO, booking, equipment, weight) that the emails mention, also in the summary | 67% (over 67 loads) |
| material from the BuySell record named in the summary | 23 of 30 (77%) |
| customer / supplier from the BuySell record kept in the summary (when the emails name them) | 52 of 80 (65%) |
| numbers written that appear in no email (possible inventions) | 18 in 100 summaries |
| speed | median 16.8 s, p95 40.6 s; median 174 output tokens |

Old pipeline: 12,290 paid calls a week, about $21.03. Open model: $0 per call; about 57 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

