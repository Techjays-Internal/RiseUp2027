# Run comparison: pipeline-1-cobaltway vs pipeline-2-cobaltway

Total: 129 vs 123.5 person-weeks (SOW estimate 95)

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 17 | 24 | +7 | P2,P3,P4 | P1,P2,P3 | **yes** |
| delivery_manager | 14 | 14 | +0 | P1,P2,P3,P4 | P1,P2,P3,P4 |  |
| devops_engineer | 14 | 12 | -2 | P1,P2,P3,P4 | P1,P2,P4 | **yes** |
| integration_engineer | 15 | 15 | +0 | P2,P3 | P2,P3 |  |
| mobile_engineer | 36 | 27 | -9 | P2,P3,P4 | P2,P3 | **yes** |
| qa_engineer | 19 | 17.5 | -1.5 | P2,P3,P4 | P1,P2,P3 | **yes** |
| tech_lead | 14 | 14 | +0 | P1,P2,P3,P4 | P1,P2,P3,P4 |  |

4 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **backend_engineer**
  - A: Backend services for jobs, proof of delivery and location (M, P2,P3,P4); Dispatch REST and WebSocket endpoints with documentation (S, P2,P3); Read replicas and data dictionary for client BI team (S, P2,P3)
  - B: Backend services (jobs, proof of delivery, sync) (M, P1,P2,P3); Dispatch REST and WebSocket API (M, P2,P3); Read replicas and data dictionary (S, P2)
- **devops_engineer**
  - A: CI/CD and backend deployment pipelines on Azure (M, P1,P2,P3,P4)
  - B: CI/CD, deployment pipelines and store release (M, P1,P2,P4)
- **mobile_engineer**
  - A: Driver app: jobs, navigation, proof of delivery, exceptions (L, P2,P3,P4); Offline-first capture queue and conflict-safe sync (L, P2,P3); English and Arabic localisation with full RTL layout (S, P2,P3); Store publication under client developer accounts (S, P4)
  - B: Driver app (jobs, navigation, proof of delivery, exceptions) (M, P2,P3); Offline-first capture and conflict-safe sync (L, P2,P3); English and Arabic localisation with RTL layout (S, P2)

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
