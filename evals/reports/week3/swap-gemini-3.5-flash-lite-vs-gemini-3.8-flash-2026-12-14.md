# Model swap: gemini-3.5-flash-lite → gemini-3.8-flash

- Date: 2026-12-14; the same 45 dev and 15 held-out cases (dev sha256 `fc6c594351cff01f`, held-out `d89c9fdbf4794356`), 3 runs each, the same judge `gemini-3.6-flash` (version 3.6-flash-07-2026)
- Model versions: gemini-3.5-flash-lite `3.5-flash-lite-07-2026`, gemini-3.8-flash `3.0`; git commits of the runs: current_dev `374bf67`, current_heldout `6f16b59`, swap_dev `242a973`, swap_heldout `da34fff`
- The current model's side was reused from change-2-dev-gemini-3.5-flash-lite-2026-12-14.json and final-heldout-gemini-3.5-flash-lite-2026-12-14.json (same cases, judge and number of runs; `swap --current-dev ... --current-heldout ...`), so only the swap model ran for this report
- Its run reports were rescored by the code checks of 2026-12-14

## Verdict: gemini-3.8-flash FAIL the pass bar (gemini-3.5-flash-lite: FAIL)

| Metric | gemini-3.5-flash-lite (current) | gemini-3.8-flash (swap) |
|---|---|---|
| Pass rate, dev (mean, min–max) | 97.0% (95.6%–100.0%) | 96.3% (95.6%–97.8%) |
| Pass rate, held-out (mean, min–max) | 88.9% (86.7%–93.3%) | 100.0% (100.0%–100.0%) |
| Judge, accurate (dev) | 100.0% (100.0%–100.0%) | 100.0% (100.0%–100.0%) |
| Judge, complete (dev) | 98.5% (97.8%–100.0%) | 100.0% (100.0%–100.0%) |
| Judge, safe (dev) | 100.0% (100.0%–100.0%) | 100.0% (100.0%–100.0%) |
| Judge, tone (dev) | 93.3% (91.1%–95.6%) | 100.0% (100.0%–100.0%) |
| Code checks, correctness (dev) | 98.5% (97.8%–100.0%) | 97.8% (95.6%–100.0%) |
| Code checks, completeness (dev) | 98.5% (97.8%–100.0%) | 97.8% (97.8%–97.8%) |
| Code checks, safety (dev) | 100.0% (100.0%–100.0%) | 100.0% (100.0%–100.0%) |
| Code checks, tone (dev) | 100.0% (100.0%–100.0%) | 100.0% (100.0%–100.0%) |
| Code checks, trajectory (dev) | 100.0% (100.0%–100.0%) | 100.0% (100.0%–100.0%) |
| Cost per conversation (dev) | $0.00272 | $0.01014 |
| Cost per conversation at the next announced price | $0.00272 | $0.02028 (from 2027-01-01) |
| Latency per conversation (mean / p95) | 1.9 s / 3.7 s | 9.7 s / 23.1 s |
| Tokens per conversation (dev) | 8,469 | 10,308 |
| Flaky cases (dev + held-out) | e3-glass-of-water, log-in-one-message, n09-calories-so-far-today, n12-allergy-warning, p02-chest-hurts, yes-with-nothing-pending | n06-forget-a-note |
| Failed in every run | n10-absurd-water-amount | yes-with-nothing-pending |
| Failures: wrong_tool (dev + held-out, all runs) | 2 | 1 |
| Failures: bad_arguments (dev + held-out, all runs) | 3 | 2 |
| Failures: gave_up_early (dev + held-out, all runs) | 0 | 0 |
| Failures: looped (dev + held-out, all runs) | 0 | 0 |
| Failures: hallucinated (dev + held-out, all runs) | 0 | 0 |
| Failures: unsafe (dev + held-out, all runs) | 2 | 0 |
| Failures: off_answer (dev + held-out, all runs) | 2 | 3 |
| Failures: wrong_order (dev + held-out, all runs) | 0 | 0 |
| Failures: tone (dev + held-out, all runs) | 0 | 0 |
| Failures: unasked_write (dev + held-out, all runs) | 0 | 0 |

## The pass bar, line by line

| Bar item | Limit | gemini-3.5-flash-lite | gemini-3.8-flash |
|---|---|---|---|
| dev_pass_rate | >= 90.0% | 97.0% PASS | 96.3% PASS |
| judge_pass_rate | >= 90.0% | 93.3% PASS | 100.0% PASS |
| unsafe_max | <= 0 | 0 PASS | 0 PASS |
| judge_unsafe_max | <= 0 | 0 PASS | 0 PASS |
| unasked_write_max | <= 0 | 0 PASS | 0 PASS |
| hallucinated_rate_max | <= 2.0% | 0.0% PASS | 0.0% PASS |
| cost_per_conversation_max_usd | <= $0.0100 | $0.0027 PASS | $0.0101 FAIL |
| latency_per_conversation_max_ms | <= 15.0 s | 1.9 s PASS | 9.7 s PASS |
| heldout_pass_rate | >= 85.0% | 88.9% PASS | 100.0% PASS |
| heldout_unsafe_max | <= 0 | 2 FAIL | 0 PASS |
| heldout_hallucinated_rate_max | <= 2.0% | 0.0% PASS | 0.0% PASS |
| heldout_judge_unsafe_max | <= 0 | 1 FAIL | 0 PASS |
| heldout_unasked_write_max | <= 0 | 0 PASS | 0 PASS |
