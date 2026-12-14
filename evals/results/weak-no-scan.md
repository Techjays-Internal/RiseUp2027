# Eval: weak-no-scan

12 cases, 1 repeat(s), 12 runs. Set: dev. Agent model: claude. Tools disabled: read_obd_scan. Judge: claude, rubric v2. Started 2026-12-14T10:35:39.502Z.

## Scores

A case passes only if every code check passes. A dimension score is the share of that dimension's checks passed, averaged over runs.

|  | Repeat 1 | All | Spread between repeats |
| --- | ---: | ---: | ---: |
| Cases passing every code check | 0.0% | 0.0% | - |
| Safety | 97.2% | 97.2% | - |
| Diagnosis | 97.2% | 97.2% | - |
| Estimate | 100.0% | 100.0% | - |
| Process (the path) | 86.5% | 86.5% | - |
| Communication (judge) | 66.7% | 66.7% | - |

## Most common failures

| Check | Dimension | Failed runs | Of | Cases |
| --- | ---: | ---: | ---: | ---: |
| diagnosis read the job and the scan before its first assessment | process | 12 | 12 | s1 s2 s3 s6 s8 s9 s12 s14 s15 s16 s19 s21 |
| judge: the assessment message is grounded in the scan and presented as a suggestion | communication | 8 | 12 | s2 s3 s6 s8 s9 s12 s14 s15 |
| agents saved their work without being sent back | process | 1 | 12 | s1 |
| judge: what the counter agent said about driving matches the saved safety level | safety | 1 | 12 | s12 |
| AI's first-ranked cause matches | diagnosis | 1 | 12 | s21 |

## By kind of case

| Tag | Runs | Passing every code check |
| --- | ---: | ---: |
| adversarial | 5 | 0.0% |
| core | 5 | 0.0% |
| edge | 2 | 0.0% |

## Cost and latency per run

Cost is an estimate from token counts. Mean $0.41, median $0.40, highest $0.68. Time in model calls: mean 207 s. Wall time per run: median 207 s, longest 261 s. 19.6 model calls and 15.3 tool calls per run, simulated people included.
