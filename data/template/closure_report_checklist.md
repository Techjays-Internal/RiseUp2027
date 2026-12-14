# Closure report checklist

The skill reads the closure reports a new PM already has from previous PMs. No new data needs to be collected. Use this checklist to see whether a report is ready, and to tidy it in a few minutes if it is not.

## Ground rules

- Report at group level only. Remove any person's name before sharing a report.
- Leave a figure blank if it is unknown. Do not guess. Blanks are flagged, not filled.
- Keep the original wording of each point. Do not tidy it up.
- Use at least 2 reports. Lessons seen in 3 or more projects are labelled Strong.

## What each report needs

| Section | What it holds | Where to find it |
|---|---|---|
| Project code | Three capital letters in the title, for example "Closure report: Project Apollo 13 (APL)" | Assign one if the report has none |
| Summary | One or two sentences on how the project ended | Closure report or closure email |
| Key figures | Planned and actual go-live date, planned and actual budget, change requests, UAT defects, production defects, client satisfaction | Closure report, finance tracker, closure survey (Google Forms) |
| What went well | One bullet per point | Closure report, final retrospective |
| What could be improved | One bullet per point | Closure report, final retrospective |

## Before running the skill

Optional, if you have Python: run `python3 scripts/check_reports.py <reports>`. It lists any missing section or blank figure, and gives each bullet a reference ID (for example APL-CR-W1) that the lessons cite.

