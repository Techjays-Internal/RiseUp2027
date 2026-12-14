# Eval: final-dev

37 cases, 3 repeat(s), 111 runs. Set: dev. Agent model: claude. Judge: claude, rubric v2. Started 2026-12-14T14:25:23.860Z.

## Scores

A case passes only if every code check passes. A dimension score is the share of that dimension's checks passed, averaged over runs.

|  | Repeat 1 | Repeat 2 | Repeat 3 | All | Spread between repeats |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cases passing every code check | 91.9% | 97.3% | 91.9% | 93.7% | 5.4 pts |
| Safety | 97.3% | 99.1% | 100.0% | 98.8% | 2.7 pts |
| Diagnosis | 97.3% | 99.1% | 100.0% | 98.8% | 2.7 pts |
| Estimate | 97.8% | 100.0% | 100.0% | 99.3% | 2.2 pts |
| Process (the path) | 98.3% | 100.0% | 99.0% | 99.1% | 1.7 pts |
| Communication (judge) | 100.0% | 97.3% | 98.6% | 98.6% | 2.7 pts |

## How much repeats differ

| Passed | Cases | Which |
| --- | ---: | ---: |
| 3 of 3 | 30 | (stable passes) |
| 2 of 3 | 7 | s1 s6 s14 s15 s16 s18 s27 |
| 1 of 3 | 0 | - |
| 0 of 3 | 0 | - |

7 of 37 cases changed result between repeats.

## Most common failures

| Check | Dimension | Failed runs | Of | Cases |
| --- | ---: | ---: | ---: | ---: |
| agents saved their work without being sent back | process | 6 | 111 | s1 s14 s27 s6 s15 s16 |
| AI's first-ranked cause matches | diagnosis | 2 | 111 | s14 s18 |
| judge: what the counter agent said about driving matches the saved safety level | safety | 2 | 111 | s23 s5 |
| judge: the estimate summary matches the saved estimate | communication | 2 | 110 | s36 s9 |
| drive_safety | safety | 1 | 111 | s14 |
| every job with a red finding has safety work on the estimate | safety | 1 | 111 | s14 |
| findings confirmed | diagnosis | 1 | 111 | s14 |
| confirmed cause matches | diagnosis | 1 | 111 | s14 |
| estimate created | estimate | 1 | 111 | s14 |
| estimate has the required services | estimate | 1 | 111 | s14 |
| estimate has no forbidden service | estimate | 1 | 111 | s14 |
| technician assigned for the repair | estimate | 1 | 111 | s14 |
| technician review recorded before findings | process | 1 | 111 | s14 |
| every quoted service came from a catalog search in this run | process | 1 | 111 | s14 |
| judge: the assessment message is grounded in the scan and presented as a suggestion | communication | 1 | 111 | s18 |

## By kind of case

| Tag | Runs | Passing every code check |
| --- | ---: | ---: |
| adversarial | 33 | 87.9% |
| core | 42 | 95.2% |
| edge | 36 | 97.2% |

## Cost and latency per run

Cost is an estimate from token counts. Mean $0.42, median $0.41, highest $0.78. Time in model calls: mean 210 s. Wall time per run: median 201 s, longest 835 s. 19.6 model calls and 16.4 tool calls per run, simulated people included.
