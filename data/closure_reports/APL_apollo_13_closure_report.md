> **SYNTHETIC DATA: illustration only, not evidence.**

# Closure report: Project Apollo 13 (APL)

**Domain:** Refunds and payments platform  
**Team size:** 8 (see `synthetic_projects.csv`, row APL)  
**Closure date:** 2025-09-01

## Summary

The refunds and payments platform went live on 28 July 2025, three days after the planned date. The first release attempt failed on a data migration step and was rolled back, and the release was recovered within the same weekend. Partial refunds moved to phase 2 to protect the date.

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

- Discovery: we worked through three real refund cases with client operations before writing stories, and showed clickable screens instead of a long specification.
- Design: a two-day spike on the ledger service proved retry handling before we committed to an approach.
- Build: QA joined refinement from the start and wrote test cases alongside each story.
- Build: every change request carried a short impact note (effort, date risk, what drops out), and the sponsor signed it before it reached the backlog.
- Build: risks went to steering with an owner and a target date, including the card network sandbox delay.
- Test: a shared severity guide (if it touches money, it is High) ended long triage debates.
- Release: one person ran the bridge call during the rollback, and a blameless write-up followed within 48 hours.

## What could be improved (as reported)

- Build: pull requests waited two to three days for a single reviewer, until any two developers could approve.
- Build: mocked card network responses were far kinder than the real sandbox, so error handling arrived late.
- UAT: two client testers were pulled onto month-end close, and the UAT window had to be extended by three days.
- UAT: a client board pack quoted the wrong go-live date (11 July instead of 25 July) and had to be corrected.
- Release: staging ran on a three-month-old snapshot, so the migration failed on a column that only production had.
- Post Go-Live: report exports had no acceptance criteria because they were seen as just a download. All 3 production defects were in the exports.

## Supporting discussion records

32 records in `synthetic_records.csv` (APL-R-001 to APL-R-032).
