> **SYNTHETIC DATA: illustration only, not evidence.**

# Closure report: Project Toy Story (TOY)

**Domain:** Legacy customer records system migration  
**Team size:** 7 (see `synthetic_projects.csv`, row TOY)  
**Closure date:** 2026-02-27

## Summary

All regions were migrated from the legacy customer records system by 30 January 2026, six weeks after the planned date. The delay came from a late start to UAT.

## Key figures

Source: `synthetic_projects.csv`, row `TOY`.

| Measure | Planned | Actual |
|---|---|---|
| Go-live date | 2025-12-19 | 2026-01-30 |
| Budget (thousands) | 350 | 371 |

| Measure | Value |
|---|---|
| Change requests logged | 4 |
| Defects found in UAT | 37 |
| Defects escaped to production | 4 |
| Client satisfaction (1 to 5) | (blank: not recorded) |

## What went well (as reported)

- Discovery: a day spent beside users found 11 undocumented workarounds in the old system.
- Design: region-by-region rollout with a two-week parallel run each time, and one champion per region.
- Build: the custom report builder was dropped with the client's signed agreement and the impact noted.
- Build: code freeze three working days before every cut-over, with a release checklist and sign-off for late changes.
- Release: rollback rehearsed twice before the region 3 cut-over.
- Post Go-Live: regional champions answered most questions before they reached the project team.

## What could be improved (as reported)

- Build: a merge reached the demo environment after QA sign-off, before the code freeze was introduced.
- Test: data mapping took twice the estimate because the old system stored dates in three formats.
- Test: Region 2 team leads questioned the change late. Most of their concerns were about training time.
- UAT: UAT start was delayed by test data availability. The masked extract was not ready and the old system's admin was on leave.
- UAT: client testers were available only for half days during year-end.
- Post Go-Live: one training session per region was not enough. Users needed a refresher after go-live, and some kept private spreadsheets.

## Supporting discussion records

30 records in `synthetic_records.csv` (TOY-R-001 to TOY-R-030).
