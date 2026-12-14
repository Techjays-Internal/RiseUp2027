> SYNTHETIC DATA: illustration only, not evidence.

# Holdout check: TOY records against the patterns from 3 projects

Data used: records_TOY.csv (30 records, TOY-R-001 to TOY-R-030). Run date: 2026-12-17.
Status: DRAFT for PM review. The patterns, labels and cards in output.md are unchanged. This page only says, for each pattern, whether the TOY records confirm it, contradict it or do not mention it.

Notes before reading:
- projects.csv has no TOY row, so there are no TOY baseline figures (slip, budget, defects, CSAT are unknown). The differentiator check in output.md still uses JUR, the largest slip and budget variance among the 3 projects (projects.csv row JUR).
- TOY is one project, so speakers are reported only as Internal team or Client.
- Input checks were done by reading the file, because check_inputs.py needs a matching projects.csv row. Findings: TOY-R-005 record_type blank; TOY-R-023 record_type blank; TOY-R-023 date '12-Dec-25' is not YYYY-MM-DD (reported as found). These records were tagged by their text.
- Confirms means at least one TOY record shows the same habit or warning sign. If counted gives what the project count would be with TOY added, for information only; the labels in output.md are not changed.

## 1. Pattern by pattern

| Pattern (label in output.md) | TOY records | Verdict | Note |
|---|---|---|---|
| Quick, open updates to the client when things go wrong (Strong) | none | Does not mention | No incident or bad-news update to the client is recorded in TOY. |
| Test environments and data that do not match production (Strong) | TOY-R-029 (closest) | Does not mention | No environment mismatch is recorded. TOY-R-029 shows production defects in old historical data, which may mean test data did not cover old records; that is an inference for the PM to judge. |
| Requirements left as headlines (Strong) | none | Does not mention | TOY shows the opposite habit (see next row). |
| Walk through real cases before writing stories (Emerging) | TOY-R-002, TOY-R-016 | Confirms | If counted: 3 of 4 projects. |
| Impact note and client sign-off for every change (Emerging) | TOY-R-010 | Confirms | If counted: 3 of 4 projects. |
| Prove the risky technical part in Design (Emerging) | TOY-R-003 (related) | Does not mention | No spike or interface contract. TOY-R-003 limited risk a different way, with a reversible region-by-region rollout chosen in Design. |
| Early clickable walkthroughs with the client (Emerging) | TOY-R-004, TOY-R-006, TOY-R-013 | Confirms | Client users tested working screens early. If counted: 3 of 4 projects; still flagged common practice, not a differentiator, because JUR-R-005 is unchanged. |
| Testing joins refinement and shares the Definition of Done (Emerging) | none | Does not mention | |
| Waiting on other teams for access, data or APIs (Emerging) | TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-018, TOY-R-019, TOY-R-020 | Confirms | First hint TOY-R-005 (Build), damage TOY-R-019 (UAT). Not early in TOY. If counted: 3 of 4 projects. |
| Saying yes to new scope without an estimate (Emerging) | none | Does not mention | TOY-R-010 shows scope being dropped with the impact noted, the opposite habit. |
| Building on an unsettled technical foundation (Emerging) | none | Does not mention | |
| Manual regression that does not fit the window (Emerging) | none | Does not mention | |
| One incident lead and a no-fault write-up (Single, APL) | none | Does not mention | No release incident is recorded in TOY. |
| Spread code review across the team (Single, APL) | none | Does not mention | |
| Agreed defect severity guide (Single, APL) | none | Does not mention | |
| Client UAT testers pulled away by month-end work (Single, APL) | TOY-R-021 | Confirms | Year-end in TOY rather than month-end. If counted: 2 of 4 projects. |
| One owner for every integration join (Single, AVG) | none | Does not mention | |
| Pair front-end and back-end work (Single, AVG) | none | Does not mention | |
| Borrowed cut-over checklist (Single, AVG) | TOY-R-012, TOY-R-017, TOY-R-024 | Confirms | A written release checklist, a code freeze and a rehearsed rollback. If counted: 2 of 4 projects. |
| Status stays green while problems grow (Single, JUR) | TOY-R-008, TOY-R-019, TOY-R-020 | Confirms | First hint TOY-R-008 (Build), damage TOY-R-019 (UAT). Not early. If counted: 2 of 4 projects. |
| Late changes going in on release day (Single, JUR) | TOY-R-009 | Confirms, in a broader form | In TOY the late merge was in Build, after test sign-off, not on release day. TOY then added a code freeze (TOY-R-012, TOY-R-017). If counted: 2 of 4 projects. |
| Retro actions carried over with no follow-up (Single, JUR) | TOY-R-020 | Partly confirms | The same problem was raised every sprint and never acted on, but no retro action list is recorded. PM to judge. |
| Builds reach testing the night before the demo (Single, JUR) | TOY-R-007 (related) | Does not mention | Testing in TOY was squeezed by late data, not late builds. |
| Sustained extra hours near release (Single, JUR) | none | Does not mention | |

No TOY record contradicts any pattern.

Key TOY quotes behind the verdicts:
- "found 11 workarounds that aren't written down anywhere" (TOY-R-002)
- "client signed off with the impact noted" (TOY-R-010)
- "We'll put forward one champion per region to test early and bring their colleagues along." (TOY-R-004)
- "we mentioned the extract delays every single sprint. just never called it a risk" (TOY-R-020)
- "UAT start delayed 3 wks waiting on test data. This was not on the risk log." (TOY-R-019)
- "Green. Sprint goals met. No new risks." (TOY-R-008)
- "our UAT testers are stretched with year-end" (TOY-R-021)
- "a merge went in after we'd signed off the build" (TOY-R-009)
- "Code freeze 3 working days before every cut-over." (TOY-R-012)
- "Rollback rehearsed twice before region 3 cutover." (TOY-R-024)

## 2. TOY themes that no pattern covers

| Theme | Type | TOY records | In their words |
|---|---|---|---|
| Users hold on to the old ways; training once is not enough | Trap | TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027 | "They won't give those up without a fight." (TOY-R-001); "half the worry was about training time, not the system" (TOY-R-016); "people needed a refresher after go-live, not just before" (TOY-R-027) |
| Client champions in each region support adoption and hypercare | Play | TOY-R-004, TOY-R-006, TOY-R-028 | "champions kept hypercare quiet" (TOY-R-028) |
| Region-by-region rollout with a parallel run | Play | TOY-R-003, TOY-R-013, TOY-R-025 | "Slower, but we can step back if a region struggles." (TOY-R-003) |
| Legacy data messier than estimated | Trap | TOY-R-011, TOY-R-014, TOY-R-023, TOY-R-029 | "data mapping took 2x the estimate" (TOY-R-014); "4 in prod, all edge cases in historical data pre-2012" (TOY-R-029) |

The user-resistance trap had its first hint in Discovery (TOY-R-001) and damage in Hypercare (TOY-R-026), so it would count as early. Each of these themes is seen in one project only, so each would be a Single-project lesson.

Records not used above: TOY-R-022 (client accepts the new go-live date) and TOY-R-030 (project closed; the client postponed the satisfaction survey, so no CSAT is available, which is also why it is unknown).

## 3. Review (PM to complete)

| Pattern | Holdout verdict | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Walk through real cases before writing stories | Confirms | | |
| Impact note and client sign-off for every change | Confirms | | |
| Early clickable walkthroughs with the client | Confirms | | |
| Waiting on other teams for access, data or APIs | Confirms | | |
| Client UAT testers pulled away by month-end work | Confirms | | |
| Borrowed cut-over checklist | Confirms | | |
| Status stays green while problems grow | Confirms | | |
| Late changes going in on release day | Confirms, in a broader form | | |
| Retro actions carried over with no follow-up | Partly confirms | | |
| All other patterns (15) | Does not mention | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
