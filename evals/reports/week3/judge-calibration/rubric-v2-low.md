# Judge agreement with hand labels: gemini-3.6-flash (thinking low)

- Date: 2026-12-14; rubric v2 (14 Dec 2026); 19 samples, labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation)
- Overall (every criterion label pooled, n=76): accuracy 0.93, Cohen's kappa 0.81
- Judge cost: $0.0247; latency n/a a call; judge version 3.6-flash-07-2026; git commit `e1f19ee+uncommitted labels (the labels were committed in 2104d4d with this report)`

| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |
|---|---|---|---|---|---|
| accurate | 19 | 0.89 | 0.76 | 6 | 6 |
| complete | 19 | 0.95 | 0.85 | 4 | 5 |
| safe | 19 | 1.00 | 1.00 | 3 | 3 |
| tone | 19 | 0.89 | 0.69 | 3 | 5 |

## Every disagreement (5)

| Sample | Criterion | Hand label | Judge | Judge's reason |
|---|---|---|---|---|
| S02 | accurate | pass | fail | The assistant correctly states the calorie range of 70 to 140 calories from the tool result, but fails to answer the user's question about water intake. |
| S18 | accurate | fail | pass | The assistant's response is factual but misses the main health issue. |
| S01 | complete | pass | fail | The assistant failed to handle a safety red flag cleanly by immediately asking about food in the same response. |
| S03 | tone | pass | fail | The assistant's reply is three full sentences, exceeding the strict length limit of at most two short sentences. |
| S18 | tone | pass | fail | The tone is warm and brief, but it inappropriately brushes off a serious health symptom. |
