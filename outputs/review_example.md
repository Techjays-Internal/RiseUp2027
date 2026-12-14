> **SYNTHETIC DATA: illustration only, not evidence.**

# Filled-in review example

This is the review section of the full blind run (`case1_full_blind/output.md`), completed by the PM on 2026-12-17. Claude drafted the patterns and labels. The PM decided every row below. Machine-readable copy: `review_decisions.csv`.

**What Claude did:** checked the inputs, tagged 128 records, counted evidence, drafted 28 patterns with quotes and labels.
**What the PM decided:** wording for new readers, one change of label (17), one label kept despite a suggestion to raise it (9), one play kept despite a common-practice flag (3).

**Summary of decisions:** 15 confirmed as drafted, 13 overridden (wording or label), 0 removed.

**Terms for new readers**
- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

## Review section (completed by the PM)
**Inputs used:** projects.csv (4 rows), records.csv (128 records: APL 32, AVG 31, JUR 35, TOY 30), 4 closure reports (APL, AVG, JUR, TOY).

**Inputs missing or flawed:** (from check_inputs.py, 10 findings)
- BLANK projects row JUR: prod_defects_escaped
- BLANK projects row TOY: client_csat_5pt (TOY-R-030 says the client postponed the survey)
- DATE NOT YYYY-MM-DD APL-R-016: '13/06/2025' (reported as found)
- BLANK APL-R-016: record_type (tagged by text)
- BLANK AVG-R-031: record_type (tagged by text)
- BLANK JUR-R-035: date (phase is Hypercare)
- BLANK TOY-R-005: record_type (tagged by text)
- DATE NOT YYYY-MM-DD TOY-R-023: '12-Dec-25' (reported as found)
- BLANK TOY-R-023: record_type (tagged by text)
- GAP AVG: no 'Client steering' records, so client voice in AVG comes only from email
- Privacy notes (not findings): every project has role groups under 3 people (see script_output.txt). Pooled across the 4 projects: Product & BA 8, Dev 13, QA 8, Delivery Manager/Architect 5 (projects.csv rows APL, AVG, JUR, TOY), so pooled group names are used only on multi-project cards.

**Quotes relied on:** APL-R-001, APL-R-002, APL-R-004, APL-R-005, APL-R-006, APL-R-007, APL-R-008, APL-R-011, APL-R-012, APL-R-013, APL-R-014, APL-R-017, APL-R-018, APL-R-019, APL-R-020, APL-R-024, APL-R-025, APL-R-026, APL-R-027, APL-R-030, AVG-R-001, AVG-R-003, AVG-R-004, AVG-R-006, AVG-R-007, AVG-R-008, AVG-R-009, AVG-R-010, AVG-R-012, AVG-R-016, AVG-R-017, AVG-R-021, AVG-R-022, AVG-R-023, AVG-R-026, AVG-R-028, AVG-R-030, JUR-R-002, JUR-R-003, JUR-R-005, JUR-R-006, JUR-R-009, JUR-R-010, JUR-R-011, JUR-R-014, JUR-R-015, JUR-R-017, JUR-R-019, JUR-R-020, JUR-R-021, JUR-R-023, JUR-R-026, JUR-R-027, JUR-R-028, JUR-R-030, JUR-R-031, JUR-R-032, JUR-R-033, JUR-R-034, JUR-R-035, TOY-R-001, TOY-R-002, TOY-R-003, TOY-R-004, TOY-R-008, TOY-R-009, TOY-R-010, TOY-R-012, TOY-R-013, TOY-R-014, TOY-R-016, TOY-R-017, TOY-R-019, TOY-R-020, TOY-R-021, TOY-R-024, TOY-R-027, TOY-R-028, TOY-R-029.

**Context or unknown:**
- Escaped defects for JUR and CSAT for TOY are unknown (blank).
- Records tagged but not placed in a pattern: APL-R-016 (defect fix, library default), APL-R-021 (client unsure of go-live date), APL-R-023 (release paused, damage record for the environment trap), APL-R-031 (thanks for support on release night), APL-R-032 (closure), AVG-R-002 (partner unit sets own priorities, used in the dependency trap), AVG-R-014, AVG-R-015 (performance scare, part of the environment trap), AVG-R-025, AVG-R-027 (UAT logins, go-live moved), JUR-R-001 (fixed date), JUR-R-029 (go-live record), TOY-R-022 (new go-live accepted), TOY-R-030 (closure, no survey).
- Links between a first hint and later damage are the drafter's reading of the records, not stated as cause in the data.
- No industry benchmark was used.

| No. | Pattern (Claude's wording) | Claude's label | PM decision | Final wording | Final type and label | PM note |
|---|---|---|---|---|---|---|
| 1 | Walk through real cases before writing stories | Strong (3 of 4) | Override (wording) | Walk through real cases with users before writing stories | Winning play, Strong | Confirmed. Type renamed for new readers. |
| 2 | Impact note and sponsor sign-off for every change | Strong (3 of 4) | Override (wording) | Write an impact note and get sponsor sign-off for every change | Winning play, Strong | Confirmed. Type renamed for new readers. |
| 3 | Quick, open updates to the client when things go wrong | Strong (3 of 4), common practice, not a differentiator | Override | Give the client quick, open updates when things go wrong | Winning play, Strong | Kept as a winning play despite the common-practice flag. The card keeps the note that it was also seen in JUR, the largest overrun. |
| 4 | Waiting on other teams for access, data or APIs | Strong (3 of 4) | Confirm | Waiting on other teams for access, data or APIs | Early failure trap, Strong |  |
| 5 | Test environments and data that do not match production | Strong (3 of 4) | Confirm | Test environments and data that do not match production | Early failure trap, Strong |  |
| 6 | Requirements left as headlines | Strong (3 of 4) | Confirm | Requirements left as headlines | Early failure trap, Strong |  |
| 7 | Prove the risky technical part in Design | Emerging (2 of 4) | Override (wording) | Prove the riskiest technical part before committing to it | Winning play, Emerging | Description expanded: in Design, run a short, time-boxed test of the least certain part (APL-R-003) or agree the interface contract with other teams before building (AVG-R-003), and decide a fallback if the test fails. |
| 8 | Early clickable walkthroughs with the client | Emerging (2 of 4), common practice, not a differentiator | Override (wording) | Show the client early clickable walkthroughs | Winning play, Emerging | Confirmed. Common-practice note kept. |
| 9 | Testing joins refinement and shares the Definition of Done | Emerging (2 of 4) | Override (wording) | Involve testers from refinement and share one Definition of Done | Winning play, Emerging | Kept Emerging. JUR-R-034 is a promise made at closure, not a practice, so it does not count as a third project. |
| 10 | Code freeze and release checklist before cut-over | Emerging (2 of 4) | Override (wording) | Freeze code and use a release checklist before cut-over | Winning play, Emerging |  |
| 11 | Saying yes to new scope without an estimate | Emerging (2 of 4) | Confirm | Saying yes to new scope without an estimate | Early failure trap, Emerging |  |
| 12 | Status stays green while problems grow | Emerging (2 of 4) | Confirm | Status stays green while problems grow | Early failure trap, Emerging |  |
| 13 | Building on an unsettled technical foundation | Emerging (2 of 4) | Confirm | Building on an unsettled technical foundation | Early failure trap, Emerging |  |
| 14 | Manual regression that does not fit the window | Emerging (2 of 4) | Override (wording) | Manual regression testing that does not fit the test window | Early failure trap, Emerging |  |
| 15 | Late changes going into a tested build | Emerging (2 of 4) | Confirm | Late changes going into a tested build | Early failure trap, Emerging |  |
| 16 | Client UAT testers pulled away by period-end work | Emerging (2 of 4) | Override (wording) | Client testers pulled away by period-end work | Early failure trap, Emerging |  |
| 17 | One incident lead and a no-fault write-up | Single-project lesson (APL) | Override (label) | One incident lead and a no-fault write-up | Winning play, Emerging | Moved from Single-project lesson to Emerging: TOY-R-024 (rollback rehearsed twice before cutover) counts as a second project. |
| 18 | Spread code review across the team | Single-project lesson (APL) | Confirm | Spread code review across the team | Winning play, Single-project lesson |  |
| 19 | Agreed defect severity guide | Single-project lesson (APL) | Override (wording) | Agree a guide to defect severity | Winning play, Single-project lesson |  |
| 20 | One owner for every integration join | Single-project lesson (AVG) | Override (wording) | One owner for every integration point | Winning play and early failure trap, Single-project lesson |  |
| 21 | Pair front-end and back-end work | Single-project lesson (AVG) | Confirm | Pair front-end and back-end work | Winning play, Single-project lesson |  |
| 22 | Retro actions carried over with no follow-up | Single-project lesson (JUR) | Confirm | Retro actions carried over with no follow-up | Early failure trap, Single-project lesson |  |
| 23 | Builds reach testing the night before the demo | Single-project lesson (JUR) | Confirm | Builds reach testing the night before the demo | Early failure trap, Single-project lesson | Overlaps with 15. |
| 24 | Sustained extra hours near release | Single-project lesson (JUR) | Confirm | Sustained extra hours near release | Early failure trap, Single-project lesson | Rests on one record (JUR-R-028). |
| 25 | Client champions in each region | Single-project lesson (TOY) | Confirm | Client champions in each region | Winning play, Single-project lesson |  |
| 26 | Region-by-region rollout with parallel runs | Single-project lesson (TOY) | Override (wording) | A region-by-region rollout with parallel runs | Winning play, Single-project lesson |  |
| 27 | Users hold on to the old ways | Single-project lesson (TOY) | Confirm | Users hold on to the old ways | Early failure trap, Single-project lesson |  |
| 28 | Legacy data messier than estimated | Single-project lesson (TOY) | Confirm | Legacy data messier than estimated | Early failure trap, Single-project lesson |  |

Reviewed by: Project manager (bootcamp author). Date: 2026-12-17.
