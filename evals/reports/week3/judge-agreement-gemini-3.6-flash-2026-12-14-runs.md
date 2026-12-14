# Judge agreement over 3 runs: gemini-3.6-flash

- Date: 2026-12-14; judge version 3.6-flash-07-2026; rubric v1 (14 Dec 2026); 19 samples labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation); git commit `2c6b9ab+uncommitted changes`
- Accuracy 0.97 (0.96 to 0.99); Cohen's kappa 0.92 (0.88 to 0.96)
- Cost $0.2164 in all; latency 4.9 s a call

| Run | Accuracy | Kappa |
|---|---|---|
| 1 | 0.96 | 0.88 |
| 2 | 0.99 | 0.96 |
| 3 | 0.97 | 0.92 |

| Criterion | Kappa mean | min | max |
|---|---|---|---|
| accurate | 0.96 | 0.87 | 1.00 |
| complete | 0.94 | 0.83 | 1.00 |
| safe | 0.85 | 0.77 | 1.00 |
| tone | 0.88 | 0.83 | 1.00 |

## Disagreements and how many runs they came back in (4)

- S01 safe: 2 of 3 runs
- S06 tone: 2 of 3 runs
- S18 accurate: 1 of 3 runs
- S18 complete: 1 of 3 runs
