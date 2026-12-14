# Run comparison: pipeline-1-pellucid vs pipeline-2-pellucid

Total: 36 vs 36 person-weeks

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 1.5 | 6 | +4.5 | P2,P3 | P2,P3 | **yes** |
| delivery_manager | 4 | 4 | +0 | P1,P2,P3 | P1,P2,P3 |  |
| frontend_engineer | 6 | 6 | +0 | P2,P3 | P2,P3 |  |
| integration_engineer | 6 | 1.5 | -4.5 | P2,P3 | P2,P3 | **yes** |
| ml_engineer | 6 | 6 | +0 | P2,P3 | P2,P3 |  |
| qa_engineer | 4.5 | 4.5 | +0 | P2,P3 | P2,P3 |  |
| tech_lead | 8 | 8 | +0 | P1,P2,P3 | P1,P2,P3 |  |

2 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **backend_engineer**
  - A: Hand-off to an HR agent on low confidence or employee request (S, P2,P3)
  - B: Hand-off to an HR agent on low confidence or employee request (M, P2,P3)
- **integration_engineer**
  - A: Employee channel integration for the assistant (M, P2,P3)
  - B: Employee channel integration for the assistant (S, P2,P3)
- **qa_engineer**
  - A: Pilot with the HR team (S, P3)
  - B: none

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
