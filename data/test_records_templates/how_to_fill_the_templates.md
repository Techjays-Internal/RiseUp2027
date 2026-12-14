# How to fill the input templates

Use these blank templates to collect real closure data in the same shape as the synthetic sample. Both open directly in Google Sheets (File > Import).

## Ground rules

- Report at group level only. Never record a person's name.
- A group tag may be reported only if it covers 3 or more people. Within one project, report only "Internal team" and "Client". Report role groups only when they are pooled across projects.
- Leave a field blank if it is unknown. Do not guess. Blanks are flagged, not filled.
- Copy free text as it was said or written. Do not tidy it up.

## projects_template.csv (one row per project)

| Field | What to enter | Where to collect it |
|---|---|---|
| project_id | Three capital letters, unique (for example ABC) | Assign it once and reuse it in records |
| project_name | Project name | Project charter |
| domain | What the product does, in one line | Project charter |
| team_size | Number of internal people on the team | Resource plan |
| product_ba_count | Product owner and business analysts | Resource plan |
| dev_count | Developers | Resource plan |
| qa_count | Testers | Resource plan |
| dm_arch_count | Delivery manager, architect and tech lead | Resource plan |
| client_participants | Client people who took part in meetings or reviews | Steering minutes, attendee lists |
| planned_start, planned_golive | Dates from the signed-off baseline, YYYY-MM-DD | Baseline plan |
| actual_golive, closure_date | Actual dates, YYYY-MM-DD | Release notes, closure sign-off |
| planned_budget_k, actual_budget_k | Budget in thousands, same currency for both | Finance tracker |
| change_requests_logged | Number of formally logged change requests | Change log |
| uat_defects | Defects raised during UAT | Defect tracker export |
| prod_defects_escaped | Defects found in production during hypercare | Support log |
| client_csat_5pt | Client satisfaction score, 1 to 5 | Closure survey (Google Forms) |

The four role counts must add up to team_size.

## records_template.csv (one row per comment, decision or note)

| Field | What to enter | Where to collect it |
|---|---|---|
| record_id | `<project_id>-R-<nnn>`, numbered in order (for example ABC-R-001) | Assign when entering |
| project_id | Same as in projects_template | |
| date | YYYY-MM-DD | Date of the meeting, email or report |
| phase | Discovery, Design, Build, Test, UAT, Release or Post Go-Live | Project plan |
| forum | Backlog refinement, Sprint retro, QA defect triage, Architecture review, Client steering, Client email, Weekly status report or Incident review | Source of the note |
| speaker_group | Product & BA, Dev, QA, Delivery Manager/Architect or Client | Who raised it (group only) |
| record_type | Best practice, Appreciation, Lesson learnt, Risk/issue or Decision | Judgement of the person entering it; leave blank if unclear |
| text | The comment, close to the original wording | Retro boards, minutes, Gmail, status reports in Google Docs |
