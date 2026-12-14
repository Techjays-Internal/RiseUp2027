> **SYNTHETIC DATA: illustration only, not evidence.**

# Closure report: Project Apollo 13 (APL)

**Domain:** Refunds and payments platform  
**Team size:** 8 (see `synthetic_projects.csv`, row APL)  
**Closure date:** 2025-09-01

## Summary

The refunds and payments platform went live on 28 July 2025, three days after the planned date, following a failed first release attempt that was rolled back and recovered within the release weekend.

## Key figures

Source: `synthetic_projects.csv`, row `APL`.

| Measure | Planned | Actual |
|---|---|---|
| Go-live date | 2025-07-25 | 2025-07-28 |
| Budget (thousands) | 420 | 446 |

| Measure | Value |
|---|---|
| Change requests logged | 6 |
| Defects found in UAT | 41 |
| Defects escaped to production | 3 |
| Client satisfaction (1 to 5) | 4.4 |

## What went well (as reported)

- Early, frequent walkthroughs with client operations.
- Design spike on the ledger service before committing to an approach.
- Structured incident handling and a blameless review after the release-night failure.

## What could be improved (as reported)

- Staging data was not representative of production.
- Reporting exports were under-specified and produced the only production defects.

## Supporting discussion records

32 records in `synthetic_records.csv` (APL-R-001 to APL-R-032).
