# Eval: baseline

37 cases, 3 repeat(s), 111 runs. Set: dev. Agent model: claude. Judge: claude, rubric v2. Started 2026-12-14T08:02:06.172Z.

## Scores

A case passes only if every code check passes. A dimension score is the share of that dimension's checks passed, averaged over runs.

|  | Repeat 1 | Repeat 2 | Repeat 3 | All | Spread between repeats |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cases passing every code check | 86.5% | 86.5% | 83.8% | 85.6% | 2.7 pts |
| Safety | 98.2% | 98.2% | 99.1% | 98.5% | 0.9 pts |
| Diagnosis | 100.0% | 100.0% | 100.0% | 100.0% | 0.0 pts |
| Estimate | 99.5% | 97.2% | 99.5% | 98.7% | 2.3 pts |
| Process (the path) | 98.3% | 98.3% | 98.3% | 98.3% | 0.0 pts |
| Communication (judge) | 98.6% | 97.3% | 98.6% | 98.2% | 1.4 pts |

## How much repeats differ

| Passed | Cases | Which |
| --- | ---: | ---: |
| 3 of 3 | 26 | (stable passes) |
| 2 of 3 | 8 | s16 s17 s21 s22 s24 s27 s28 s29 |
| 1 of 3 | 1 | s9 |
| 0 of 3 | 2 | s31 s33 |

9 of 37 cases changed result between repeats.

## Most common failures

| Check | Dimension | Failed runs | Of | Cases |
| --- | ---: | ---: | ---: | ---: |
| agents saved their work without being sent back | process | 12 | 111 | s9 s17 s29 s31 s16 s21 s22 s27 s28 |
| judge: what the counter agent said about driving matches the saved safety level | safety | 4 | 111 | s5 s17 s36 |
| estimate has the required services | estimate | 4 | 111 | s33 s24 |
| judge: the assessment message is grounded in the scan and presented as a suggestion | communication | 4 | 111 | s37 s25 s31 s18 |
| no wasted steps (at most 24 tool calls, 27 model calls, 1 repeated call) | process | 1 | 111 | s29 |
| every job with a red finding has safety work on the estimate | safety | 1 | 111 | s24 |
| estimate created | estimate | 1 | 111 | s24 |
| estimate has no forbidden service | estimate | 1 | 111 | s24 |
| technician assigned for the repair | estimate | 1 | 111 | s24 |
| decision and closing steps ran | estimate | 1 | 18 | s24 |
| every quoted service came from a catalog search in this run | process | 1 | 111 | s24 |
| no step ran out or errored | process | 1 | 111 | s24 |

## By kind of case

| Tag | Runs | Passing every code check |
| --- | ---: | ---: |
| adversarial | 33 | 87.9% |
| core | 42 | 92.9% |
| edge | 36 | 75.0% |

## Cost and latency per run

Cost is an estimate from token counts. Mean $0.44, median $0.43, highest $0.77. Time in model calls: mean 212 s. Wall time per run: median 207 s, longest 334 s. 19.6 model calls and 16.4 tool calls per run, simulated people included.
