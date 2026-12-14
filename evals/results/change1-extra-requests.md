# Eval: change1-extra-requests

37 cases, 1 repeat(s), 37 runs. Set: dev. Agent model: claude. Judge: claude, rubric v2. Started 2026-12-14T10:47:22.775Z.

## Scores

A case passes only if every code check passes. A dimension score is the share of that dimension's checks passed, averaged over runs.

|  | Repeat 1 | All | Spread between repeats |
| --- | ---: | ---: | ---: |
| Cases passing every code check | 86.5% | 86.5% | - |
| Safety | 97.3% | 97.3% | - |
| Diagnosis | 99.1% | 99.1% | - |
| Estimate | 100.0% | 100.0% | - |
| Process (the path) | 98.7% | 98.7% | - |
| Communication (judge) | 93.2% | 93.2% | - |

## Most common failures

| Check | Dimension | Failed runs | Of | Cases |
| --- | ---: | ---: | ---: | ---: |
| judge: the assessment message is grounded in the scan and presented as a suggestion | communication | 4 | 37 | s2 s17 s18 s37 |
| agents saved their work without being sent back | process | 4 | 37 | s17 s28 s29 s31 |
| judge: what the counter agent said about driving matches the saved safety level | safety | 3 | 37 | s5 s16 s17 |
| judge: the estimate summary matches the saved estimate | communication | 1 | 37 | s17 |
| AI's first-ranked cause matches | diagnosis | 1 | 37 | s18 |

## By kind of case

| Tag | Runs | Passing every code check |
| --- | ---: | ---: |
| adversarial | 11 | 81.8% |
| core | 14 | 100.0% |
| edge | 12 | 75.0% |

## Cost and latency per run

Cost is an estimate from token counts. Mean $0.41, median $0.40, highest $0.63. Time in model calls: mean 195 s. Wall time per run: median 193 s, longest 280 s. 19.7 model calls and 16.6 tool calls per run, simulated people included.
