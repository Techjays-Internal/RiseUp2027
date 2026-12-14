> **SYNTHETIC DATA: illustration only, not evidence.**

# Closure report: Project Jurassic Park (JUR)

**Domain:** Retail sales and supplier analytics dashboard  
**Team size:** 9 (see `synthetic_projects.csv`, row JUR)  
**Closure date:** 2025-11-07

## Summary

The analytics dashboard went live on 17 October 2025 with full scope, including the supplier view and planning exports, about 16 weeks after the original date. Timelines were affected by evolving business requirements.

## Key figures

Source: `synthetic_projects.csv`, row `JUR`.

| Measure | Planned | Actual |
|---|---|---|
| Go-live date | 2025-06-30 | 2025-10-17 |
| Budget (thousands) | 380 | 512 |

| Measure | Value |
|---|---|
| Change requests logged | 3 |
| Defects found in UAT | 118 |
| Defects escaped to production | (blank: not recorded) |
| Client satisfaction (1 to 5) | 2.8 |

## What went well (as reported)

- Build: rapid early progress and strong initial client engagement.
- Test: pausing new features for three sprints to put a proper data layer in stabilised performance.
- Post Go-Live: the team remained responsive to the client throughout.

## What could be improved (as reported)

- Discovery: requirements evolved during delivery. The requirements workshop was cut to half a day.
- Design: technical foundations required additional investment mid-project. The data layer proposed in January was deferred until after the MVP.
- Build: the supplier view and regional exports were added without a formal estimate. The change log records 3 change requests, though the team counted more additions agreed in meetings.
- Build: status reporting could have flagged the slippage sooner.
- Build: builds often reached QA the evening before sprint review, and regression testing was manual.
- Release: the team worked several weekends in a row near release.
- Release: a late change merged two hours before go-live broke single sign-on. There was no code freeze.

## Supporting discussion records

35 records in `synthetic_records.csv` (JUR-R-001 to JUR-R-035).
