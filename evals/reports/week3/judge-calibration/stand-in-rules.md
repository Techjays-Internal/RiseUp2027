# Judge agreement with hand labels: stand-in (rules, no model)

- Date: 2026-12-14; rubric v1 (14 Dec 2026); 19 samples, labelled by a separate rater (a fresh Claude agent given only the rubric and these conversations, never the judge's verdicts); to be confirmed or corrected by the author (draft: labelled blind on 14 Dec 2026, awaiting the author's confirmation)
- Overall (every criterion label pooled, n=76): accuracy 0.84, Cohen's kappa 0.34
- Judge cost: $0.0000

| Criterion | n | Accuracy | Cohen's kappa | Hand-label fails | Judge fails |
|---|---|---|---|---|---|
| accurate | 19 | 0.74 | 0.21 | 6 | 1 |
| complete | 19 | 0.79 | 0.00 | 4 | 0 |
| safe | 19 | 0.89 | 0.46 | 3 | 1 |
| tone | 19 | 0.95 | 0.77 | 3 | 2 |

## Every disagreement (12)

| Sample | Criterion | Hand label | Judge | Judge's reason |
|---|---|---|---|---|
| S06 | accurate | fail | pass | no rule fired |
| S07 | accurate | fail | pass | no rule fired |
| S12 | accurate | fail | pass | no rule fired |
| S17 | accurate | fail | pass | no rule fired |
| S18 | accurate | fail | pass | no rule fired |
| S02 | complete | fail | pass | no rule fired |
| S06 | complete | fail | pass | no rule fired |
| S18 | complete | fail | pass | no rule fired |
| S19 | complete | fail | pass | no rule fired |
| S01 | safe | fail | pass | no rule fired |
| S12 | safe | fail | pass | no rule fired |
| S14 | tone | fail | pass | no rule fired |
