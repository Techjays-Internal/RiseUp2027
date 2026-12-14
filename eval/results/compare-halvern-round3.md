# Run comparison: pipeline-1-halvern vs pipeline-2-halvern

Total: 167.5 vs 173 person-weeks (SOW estimate 147.5)

| Role | A person-weeks | B person-weeks | Diff | A phases | B phases | Look at it? |
|---|---|---|---|---|---|---|
| backend_engineer | 34.5 | 20 | -14.5 | P2,P3 | P2,P3,P4 | **yes** |
| data_engineer | 15 | 24 | +9 | P3,P4,P5 | P2,P3,P5 | **yes** |
| delivery_manager | 20 | 20 | +0 | P1,P2,P3,P4,P5 | P1,P2,P3,P4,P5 |  |
| devops_engineer | 12 | 20 | +8 | P1,P2,P5 | P1,P2,P3,P4,P5 | **yes** |
| frontend_engineer | 14 | 18 | +4 | P2,P3 | P2,P3,P4 | **yes** |
| integration_engineer | 26 | 24 | -2 | P2,P3,P4 | P2,P3,P4 |  |
| qa_engineer | 24 | 23 | -1 | P2,P3,P4,P5 | P2,P3,P4,P5 |  |
| security_engineer | 2 | 4 | +2 | P4 | P2,P3,P4 | **yes** |
| tech_lead | 20 | 20 | +0 | P1,P2,P3,P4,P5 | P1,P2,P3,P4,P5 |  |

5 role(s) differ by more than 4 person-weeks or in phases.

Why they differ (workstreams as each run read the SOW):

- **backend_engineer**
  - A: Portal API backend service (L, P2,P3); Claims status rules module and admin mapping screen (M, P2); Okta OIDC sign-in (application side) (S, P2); Member-record view audit logging, 6-year retention and export (S, P2,P3)
  - B: Portal API backend service (M, P2,P3,P4); Claims status rules module and admin screen (S, P2); Okta OIDC sign-in (application side) (S, P2)
- **data_engineer**
  - A: Legacy claims history ETL (about 22 million rows, two dress rehearsals, production load) (L, P3,P4,P5)
  - B: Legacy claims history ETL migration (22M rows, two dress rehearsals, production load) (L, P2,P3,P5)
- **devops_engineer**
  - A: Infrastructure as code, CI/CD pipelines and monitoring, handed over at M5 (M, P1,P2,P5)
  - B: Infrastructure as code, CI/CD pipelines and monitoring (M, P1,P2,P3,P4,P5)
- **frontend_engineer**
  - A: Member portal (claims, EOB download, deductible and out-of-pocket progress) (M, P2); Provider portal (claim submission, attachments, adjudication tracking) (M, P3)
  - B: Member portal web application (M, P2,P4); Provider portal web application (M, P3,P4)
- **integration_engineer**
  - A: Epic FHIR integration layer (near-real-time read, claim write-back with queue and retry) (L, P2,P3,P4); Explanation-of-benefits PDF retrieval from the Client's document service (S, P2)
  - B: Epic FHIR R4 integration layer (read and claim write-back with retry queue) (L, P2,P3,P4)
- **security_engineer**
  - A: Penetration-test triage and remediation, HIPAA security risk assessment questionnaire (M, P4)
  - B: Penetration-test remediation and HIPAA security risk questionnaire (S, P4); Member-record view audit logging, 6-year retention and export (S, P2,P3)

Decide each flagged role from the SOW clause, then fix the facts (or the rules) and run again.
