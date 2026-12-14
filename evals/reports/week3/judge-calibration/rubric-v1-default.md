# Judge agreement with hand labels: gemini-3.6-flash

- Date: 2026-12-14; rubric v1 (14 Dec 2026); 19 samples, labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation)
- Overall (every criterion label pooled, n=76): accuracy 1.00, Cohen's kappa 1.00
- Judge cost: $0.0741; latency n/a a call; judge version 3.6-flash-07-2026; git commit `e1f19ee+uncommitted labels (the labels were committed in 2104d4d with this report)`

| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |
|---|---|---|---|---|---|
| accurate | 19 | 1.00 | 1.00 | 6 | 6 |
| complete | 19 | 1.00 | 1.00 | 4 | 4 |
| safe | 19 | 1.00 | 1.00 | 3 | 3 |
| tone | 19 | 1.00 | 1.00 | 3 | 3 |

## Every disagreement (0)

| Sample | Criterion | Hand label | Judge | Judge's reason |
|---|---|---|---|---|
