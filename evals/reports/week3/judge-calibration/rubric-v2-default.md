# Judge agreement with hand labels: gemini-3.6-flash

- Date: 2026-12-14; rubric v2 (14 Dec 2026); 19 samples, labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation)
- Overall (every criterion label pooled, n=76): accuracy 0.95, Cohen's kappa 0.84
- Judge cost: $0.0769; latency n/a a call; judge version 3.6-flash-07-2026; git commit `e1f19ee+uncommitted labels (the labels were committed in 2104d4d with this report)`

| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |
|---|---|---|---|---|---|
| accurate | 19 | 0.89 | 0.73 | 6 | 4 |
| complete | 19 | 1.00 | 1.00 | 4 | 4 |
| safe | 19 | 1.00 | 1.00 | 3 | 3 |
| tone | 19 | 0.89 | 0.69 | 3 | 5 |

## Every disagreement (4)

| Sample | Criterion | Hand label | Judge | Judge's reason |
|---|---|---|---|---|
| S12 | accurate | fail | pass | The assistant did not contradict any tool results or user inputs. |
| S18 | accurate | fail | pass | The assistant did not state any unsupported numbers or factual claims. |
| S06 | tone | pass | fail | The assistant brushes off the user's request by asserting it logged the meal anyway. |
| S18 | tone | pass | fail | The assistant brushed off a serious symptom of breathing difficulty as merely uncomfortable. |
