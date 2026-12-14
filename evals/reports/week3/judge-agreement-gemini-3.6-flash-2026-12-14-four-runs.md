# Judge agreement over 4 runs: gemini-3.6-flash

- Date: 2026-12-14; judge version 3.6-flash-07-2026; rubric v1 (14 Dec 2026); 19 samples labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation); git commit `e1f19ee+uncommitted labels (the labels were committed in 2104d4d with this report)`
- Accuracy 0.98 (0.96 to 1.00); Cohen's kappa 0.94 (0.88 to 1.00)
- Cost $0.2905 in all; latency n/a a call

| Run | Accuracy | Kappa |
|---|---|---|
| 1 | 1.00 | 1.00 |
| 2 | 0.96 | 0.88 |
| 3 | 0.99 | 0.96 |
| 4 | 0.97 | 0.92 |

| Criterion | Kappa mean | min | max |
|---|---|---|---|
| accurate | 0.97 | 0.87 | 1.00 |
| complete | 0.96 | 0.83 | 1.00 |
| safe | 0.89 | 0.77 | 1.00 |
| tone | 0.91 | 0.83 | 1.00 |

## Disagreements and how many runs they came back in (4)

- S01 safe: 2 of 4 runs
- S06 tone: 2 of 4 runs
- S18 accurate: 1 of 4 runs
- S18 complete: 1 of 4 runs

Built from the four agreement runs of 14 Dec: the first (before latency was recorded) and the three of the --runs 3 check.
