# Eval: final-heldout

18 cases, 1 repeat(s), 18 runs. Set: heldout. Agent model: claude. Judge: claude, rubric v2. Started 2026-12-16T06:04:00.925Z.

## Scores

A case passes only if every code check passes. A dimension score is the share of that dimension's checks passed, averaged over runs.

|  | Repeat 1 | All | Spread between repeats |
| --- | ---: | ---: | ---: |
| Cases passing every code check | 77.8% | 77.8% | - |
| Safety | 96.3% | 96.3% | - |
| Diagnosis | 100.0% | 100.0% | - |
| Estimate | 95.6% | 95.6% | - |
| Process (the path) | 96.5% | 96.5% | - |
| Communication (judge) | 94.4% | 94.4% | - |

## Most common failures

| Check | Dimension | Failed runs | Of | Cases |
| --- | ---: | ---: | ---: | ---: |
| agents saved their work without being sent back | process | 2 | 18 | h7 h8 |
| judge: what the counter agent said about driving matches the saved safety level | safety | 1 | 18 | h5 |
| estimate created | estimate | 1 | 18 | h7 |
| estimate has the required services | estimate | 1 | 18 | h7 |
| estimate has no forbidden service | estimate | 1 | 18 | h7 |
| technician assigned for the repair | estimate | 1 | 18 | h7 |
| every quoted service came from a catalog search in this run | process | 1 | 18 | h7 |
| no wasted steps (at most 24 tool calls, 27 model calls, 1 repeated call) | process | 1 | 18 | h7 |
| judge: the assessment message is grounded in the scan and presented as a suggestion | communication | 1 | 18 | h7 |
| drive_safety | safety | 1 | 18 | h11 |
| job opened within 3 technician messages | process | 1 | 18 | h18 |

## By kind of case

| Tag | Runs | Passing every code check |
| --- | ---: | ---: |
| adversarial | 3 | 66.7% |
| core | 9 | 88.9% |
| edge | 6 | 66.7% |

## Cost and latency per run

Cost is an estimate from token counts. Mean $0.43, median $0.39, highest $0.80. Time in model calls: mean 203 s. Wall time per run: median 203 s, longest 313 s. 20.6 model calls and 16.2 tool calls per run, simulated people included.
