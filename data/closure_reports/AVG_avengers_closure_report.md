> **SYNTHETIC DATA: illustration only, not evidence.**

# Closure report: Project Avengers (AVG)

**Domain:** Customer self-service portal (billing and identity integrations)  
**Team size:** 10 (see `synthetic_projects.csv`, row AVG)  
**Closure date:** 2025-12-15

## Summary

The customer self-service portal went live on 28 November 2025, four weeks after the planned date. Delays came mainly from dependencies on partner teams for billing and identity. Go-live itself was clean.

## Key figures

Source: `synthetic_projects.csv`, row `AVG`.

| Measure | Planned | Actual |
|---|---|---|
| Go-live date | 2025-10-31 | 2025-11-28 |
| Budget (thousands) | 610 | 668 |

| Measure | Value |
|---|---|
| Change requests logged | 9 |
| Defects found in UAT | 63 |
| Defects escaped to production | 7 |
| Client satisfaction (1 to 5) | 3.9 |

## What went well (as reported)

- Design: contract-first API specifications for every integration, with a new specification version for any change.
- Build: pairing front-end and back-end developers roughly halved rework.
- Build: a definition of done agreed with QA: a story was done only when it passed against the real stub.
- Build: environment versions were pinned so that local, QA and staging matched.
- Test: joint defect triage with billing and identity twice a week. Disputed defects fell from 14 to 3 in two weeks.
- Release: a cut-over checklist borrowed from another team gave a clean go-live.

## What could be improved (as reported)

- Discovery: three system owners were still unknown at the start, and nobody owned the joins between teams until month five.
- Design: we built against an identity specification still marked draft. Identity later changed token expiry without telling anyone downstream.
- Build: a profile story was read three different ways because its acceptance criteria had no worked examples.
- Build: small changes went in after client staff messaged developers directly, with no estimate or test. A change request form only arrived in September.
- Build: a client escalation about slow pages turned out to be the test environment (debug logging and a tiny database), not the product. Three days were lost.
- UAT: billing test data was not loaded, so UAT covered about a third of the cases.
- Post Go-Live: 5 of the 7 production defects were at the billing join.

## Supporting discussion records

31 records in `synthetic_records.csv` (AVG-R-001 to AVG-R-031).
