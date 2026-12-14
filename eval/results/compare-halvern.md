# Run comparison: pipeline-1-halvern vs pipeline-2-halvern

Total: 167.5 vs 160 person-weeks (SOW estimate 147.5)

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 35.5 | 24 | -11.5 | P2,P3,P4 | P2,P3,P4 | **yes** |
| data_engineer | 12 | 12 | +0 | P3,P5 | P3,P5 |  |
| delivery_manager | 20 | 20 | +0 | P1,P2,P3,P4,P5 | P1,P2,P3,P4,P5 |  |
| devops_engineer | 18 | 20 | +2 | P1,P2,P3,P5 | P1,P2,P3,P4,P5 | **yes** |
| frontend_engineer | 14 | 14 | +0 | P2,P3 | P2,P3 |  |
| integration_engineer | 24 | 26 | +2 | P2,P3,P4 | P2,P3,P4 |  |
| qa_engineer | 23.5 | 20.5 | -3 | P2,P3,P4,P5 | P2,P3,P4,P5 |  |
| security_engineer | 0.5 | 3.5 | +3 | P4 | P3,P4 | **yes** |
| tech_lead | 20 | 20 | +0 | P1,P2,P3,P4,P5 | P1,P2,P3,P4,P5 |  |

3 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **backend_engineer**
  - A: Portal API backend (M, P2,P3,P4); Claims status rules module and admin mapping (M, P2,P3); Okta OIDC sign-in (application side) (S, P2); Audit logging, 6-year retention and export (S, P2,P3)
  - B: Portal API backend service (M, P2,P3,P4); Claims status rules module and admin screen (M, P2)
- **devops_engineer**
  - A: Infrastructure as code, CI/CD and monitoring (M, P1,P2,P3,P5)
  - B: Infrastructure as code, CI/CD pipelines and monitoring (M, P1,P2,P3,P4,P5)
- **integration_engineer**
  - A: Epic FHIR integration layer (read and write-back with retry queue) (L, P2,P3,P4)
  - B: Okta OIDC sign-in (application side) (S, P2); Epic FHIR R4 integration layer (read and claim post-back with queue and retry) (L, P2,P3,P4)
- **security_engineer**
  - A: Pen-test remediation and HIPAA security questionnaire (S, P4)
  - B: Penetration-test remediation and HIPAA security risk questionnaire (M, P4); Audit logging with 6-year retention and export (S, P3)

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
