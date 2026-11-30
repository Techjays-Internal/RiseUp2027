# First run (300 emails, before the masking fix): Qwen3.5-2B-Q4_K_M.gguf on CPU, masked emails

Run 2026-12-04 20:55. Every number below is computed on masked text only.

## Keep / skip (300 unseen emails the rules leave unclear; 36 skipped by the old pipeline, 42 ended up on a linked load)

| | AUC | skips at 0 mattered lost | old skips caught | skips at 2 mattered lost | old skips caught | speed |
|---|---|---|---|---|---|---|
| TF-IDF, trained on 10k masked emails | 0.901 | 7 | 6 of 36 | 41 | 22 of 36 | about 1 ms |
| open model, zero-shot | 0.723 | 5 | 1 of 36 | 17 | 7 of 36 | median 1.5 s, p95 3.2 s |
| average of both | 0.884 | 5 | 5 of 36 | 38 | 21 of 36 | both |

Old pipeline: 28,539 paid calls a week, about $3.70. Open model: $0 per call; about 12 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## Invoice or not (300 emails with a billing hint; label = old pipeline's paid-model flag)

| | AUC | precision | recall | accuracy | speed |
|---|---|---|---|---|---|
| rules (no model) | 0.590 | 63% | 40% | 66% | under 1 ms |
| open model, zero-shot | 0.744 | 43% | 91% | 48% | median 1.3 s, p95 3.6 s |

Old pipeline: 3,904 paid calls a week, about $1.52. Open model: $0 per call; about 1 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## New-load request or existing load (141 no-number emails on linked loads)

| | AUC | precision | recall | accuracy | speed |
|---|---|---|---|---|---|
| rules (no model) | 0.722 | 71% | 59% | 75% | under 1 ms |
| open model, zero-shot | 0.669 | 67% | 19% | 65% | median 1.6 s, p95 4.6 s |

Old pipeline: 25,210 paid calls a week, about $8.64. Open model: $0 per call; about 11 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

## Portal summaries (20 recent loads an account manager linked)

| | result |
|---|---|
| valid JSON with an overall summary | 20 of 20 |
| facts (numbers, dates, prices) in the old summary and the emails, also in the new one | 80% (over 15 loads) |
| numbers written that appear in no email (possible inventions) | 4 in 20 summaries |
| hauler section empty in both, or filled in both | 2 of 20 |
| speed | median 10.6 s, p95 20.1 s; median 156 output tokens |

Old pipeline: 12,290 paid calls a week, about $21.03. Open model: $0 per call; about 35 CPU-hours a week at the speed measured here (one process on the dev machine; a dedicated server is faster).

