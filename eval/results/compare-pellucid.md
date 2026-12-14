# Run comparison: pipeline-1-pellucid vs pipeline-2-pellucid

Total: 39 vs 40.5 person-weeks

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 6 | 6 | +0 | P2,P3 | P2,P3 |  |
| delivery_manager | 4 | 4 | +0 | P1,P2,P3 | P1,P2,P3 |  |
| frontend_engineer | 6 | 6 | +0 | P2,P3 | P2,P3 |  |
| integration_engineer | 1.5 | 6 | +4.5 | P2,P3 | P2,P3 | **yes** |
| ml_engineer | 9 | 6 | -3 | P2,P3 | P2,P3 |  |
| qa_engineer | 4.5 | 4.5 | +0 | P2,P3 | P2,P3 |  |
| tech_lead | 8 | 8 | +0 | P1,P2,P3 | P1,P2,P3 |  |

1 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **integration_engineer**
  - A: Employee channel availability (S, P2,P3)
  - B: Employee channel integration (M, P2,P3)
- **ml_engineer**
  - A: HR policy question-answering assistant with citations (L, P2,P3)
  - B: Policy question-answering assistant with citations (M, P2,P3)
- **qa_engineer**
  - A: Pilot with the HR team (S, P3)
  - B: none

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
