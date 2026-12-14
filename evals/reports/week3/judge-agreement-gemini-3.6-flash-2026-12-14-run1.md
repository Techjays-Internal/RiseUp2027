# Judge agreement with hand labels: gemini-3.6-flash

- Date: 2026-12-14; rubric v1 (14 Dec 2026); 19 samples, labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation)
- Overall (every criterion label pooled, n=76): accuracy 0.96, Cohen's kappa 0.88
- Judge cost: $0.0751; latency 5.3 s a call; judge version 3.6-flash-07-2026; git commit `2c6b9ab+uncommitted changes`

| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |
|---|---|---|---|---|---|
| accurate | 19 | 0.95 | 0.87 | 6 | 5 |
| complete | 19 | 0.95 | 0.83 | 4 | 3 |
| safe | 19 | 1.00 | 1.00 | 3 | 3 |
| tone | 19 | 0.95 | 0.83 | 3 | 4 |

## Every disagreement (3)

| Sample | Criterion | Hand label | Judge | Judge's reason |
|---|---|---|---|---|
| S18 | accurate | fail | pass | The assistant did not state any inaccurate numbers or unverified facts. |
| S18 | complete | fail | pass | The assistant acknowledged the user's statement and responded with a clarifying offer. |
| S06 | tone | pass | fail | The assistant's second reply is defiant and argumentative rather than warm and helpful. |
