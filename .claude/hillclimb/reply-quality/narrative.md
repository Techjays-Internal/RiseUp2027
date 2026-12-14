| round | change (one line) | test reply_ok | train reply_ok | test code_pass | s/conv (median) | model calls | words/reply | judge split | kept |
|---|---|---|---|---|---|---|---|---|---|
| 0 | baseline (re-graded: judge sees store date) | 77.9% ± 12.5 | 86.8% ± 9.5 | 97.1% | 21.4 | 4.39 | 65.8 | 13.2% | yes |
| 1 | own-work claims must match tool calls; act results spelled out | 80.9% (paired +2.9 ± 13.7) | 86.8% (+0.0 ± 10.1) | 91.2% (−5.9 ± 9.0) | 20.6 | 4.35 | 66.4 | 10.3% | reverted |
| 2 | code: return-by dates on returns options; P3 message "prepared, not a failure" | 80.9% (paired +2.9 ± 10.1) | 85.3% (−1.5 ± 12.1) | 95.6% (−1.5 ± 5.0; one H-05 check false failure) | 21.3 | 4.39 | 65.2 | 19.1% | yes |

Final: round 2 kept (code fixes). All 68 cases: reply_ok 82.4% -> 83.1% (+0.7 ± 7.8), code_pass 95.6% -> 97.8% (+2.2 ± 4.3); targeted cases reply_ok 5/10 -> 9/10. Paired CIs are 95% over per-case differences (34 cases per split, 2 reps).

Round 1 targeted the agent describing its own work beyond what its tool calls show (6 of 68 train
conversations). It did not reduce that behavior (status_honest fails 6 -> 9 across all 136), though it
cut clear_confirm fails 5 -> 1 and reason_given 16 -> 11. Test moved +2.9 points, well inside the
±13.7 paired noise; train was flat and the code-check guardrail moved −5.9 on test. Reverted.

The main finding so far is about resolution, not the prompt: at 34 held-out cases x 2 reps the paired
noise on reply_ok is about ±13 points, while the analyzer's best single behavior was worth at most ~9
points on train. A one-change round on this eval cannot be told apart from noise.
