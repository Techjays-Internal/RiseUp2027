# Run comparison: pipeline-1-cobaltway vs pipeline-2-cobaltway

Total: 138.5 vs 113.5 person-weeks (SOW estimate 95)

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 24 | 12 | -12 | P1,P2,P3,P4 | P2,P3 | **yes** |
| data_engineer | 2.5 | 2 | -0.5 | P2,P3 | P2 | **yes** |
| delivery_manager | 14 | 14 | +0 | P1,P2,P3,P4 | P1,P2,P3,P4 |  |
| devops_engineer | 14 | 12 | -2 | P1,P2,P3,P4 | P1,P2,P4 | **yes** |
| integration_engineer | 15 | 15 | +0 | P2,P3 | P2,P3 |  |
| mobile_engineer | 35.5 | 27.5 | -8 | P2,P3,P4 | P2,P3,P4 | **yes** |
| qa_engineer | 19.5 | 17 | -2.5 | P1,P2,P3,P4 | P2,P3,P4 | **yes** |
| tech_lead | 14 | 14 | +0 | P1,P2,P3,P4 | P1,P2,P3,P4 |  |

5 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **backend_engineer**
  - A: Backend services for jobs, proof of delivery, location and sync (M, P1,P2,P3,P4); Dispatch REST and WebSocket API including live truck positions (M, P2,P3)
  - B: Backend services behind the driver app (jobs, proof of delivery, sync) (M, P2,P3); Dispatch REST and WebSocket endpoints with documentation (S, P2)
- **data_engineer**
  - A: Read replicas and data dictionary for the Client's BI team (S, P2,P3)
  - B: Read replicas and data dictionary for the Client's data team (S, P2)
- **devops_engineer**
  - A: CI/CD and backend deployment pipelines on Azure (M, P1,P2,P3,P4)
  - B: Azure infrastructure, CI/CD and backend deployment pipelines (M, P1,P2,P4)
- **mobile_engineer**
  - A: Driver app (jobs, navigation, proof of delivery, exceptions) for Android and iOS (L, P2,P3,P4); Offline-first operation and conflict-safe sync (L, P2,P3); English and Arabic localisation with full right-to-left layout (S, P2); App store publishing under the Client's developer accounts (S, P4)
  - B: Driver app: jobs, navigation, proof of delivery, exceptions (Android and iOS) (M, P2,P3); Offline-first operation and duplicate-free sync with conflict handling (L, P2,P3); English and Arabic localisation with full right-to-left layout (S, P2); App store publishing under the Client's developer accounts (S, P4)
- **qa_engineer**
  - A: Telematics ingest load test at 3 times fleet volume (S, P3); Automated UI testing on real Android and iOS devices (M, P2,P3); Field pilot ride-alongs and pilot defect fixing (S, P3)
  - B: Telematics ingest load test at 3 times fleet volume for 2 hours (S, P3); Automated UI tests on real Android and iOS devices (M, P2,P3,P4); Field pilot ride-alongs and pilot defect fixing (S, P3)

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
