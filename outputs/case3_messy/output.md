> SYNTHETIC DATA: illustration only, not evidence.

# Plays and traps: draft for PM review

Data used: projects.csv, records.csv, JUR_jurassic_park_closure_report.md (no closure report for TOY). Run date: 2026-12-17. Projects: 2. Records: 65.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

These patterns are hypotheses for a new PM to check, not proven rules. Both scripts were run with code execution; their exact output is saved in script_output.txt.

Read this first: with only 2 projects, no pattern can be Strong (that needs 3 or more). The inputs also have gaps that affect the analysis: JUR's actual go-live date is blank in projects.csv, so JUR's slip is unknown, and TOY's team size does not match its role counts. Both are listed in the review section and neither has been corrected.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|
| JUR | unknown (blank) | +132, +34.7% | 118 | unknown (blank) | 2.8 | projects.csv row JUR |
| TOY | 42 | +21, +6.0% | 37 | 4 | unknown (blank) | projects.csv row TOY |

Change requests logged: JUR 3 (projects.csv row JUR), TOY 4 (projects.csv row TOY).

Largest go-live slip: TOY (42 days, projects.csv row TOY), but only because it is the only project with a figure. JUR's slip is unknown: actual_golive is blank in projects.csv row JUR. The JUR closure report (line 19) gives an actual go-live of 2025-10-17 and JUR-R-029 says "Live, almost 16 weeks after the original date." (JUR-R-029). These are not projects.csv figures, so no slip is computed from them; the PM should confirm the date. Largest budget variance: JUR (+34.7%, projects.csv row JUR).

Effect on the differentiator check: a play seen in JUR (largest budget variance) is flagged. A play seen in TOY is also flagged on the data as given (largest known slip), but that flag is provisional: if the PM confirms JUR's go-live date, JUR would likely be the largest on both measures and the TOY flags would be lifted.

## 2. Evidence matrix
Symbols: ✓ seen, – not seen. Play = helped. Trap = hurt. Where a pattern has both sides, each cell says which side it shows.
| Pattern | Type | JUR | TOY | Label |
|---|---|---|---|---|
| Code freeze before cut-over | Play and trap | ✓ Seen (trap): JUR-R-030, JUR-R-031 | ✓ Seen (trap, then play): TOY-R-009, TOY-R-012, TOY-R-017 | Emerging: seen in 2 of 2 projects |
| Scope changes go through an impact check | Play and trap | ✓ Seen (trap): JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027 | ✓ Seen (play): TOY-R-010 | Emerging: seen in 2 of 2 projects |
| Watch real users before writing requirements | Play and trap | ✓ Seen (trap): JUR-R-002, JUR-R-025 | ✓ Seen (play): TOY-R-002 | Emerging: seen in 2 of 2 projects |
| Client users hands-on early | Play | ✓ Seen: JUR-R-005 | ✓ Seen: TOY-R-004, TOY-R-006, TOY-R-013, TOY-R-028 | Emerging: seen in 2 of 2 projects |
| Status stays green while problems grow | Trap | ✓ Seen: JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035 | ✓ Seen: TOY-R-008, TOY-R-019, TOY-R-020 | Emerging: seen in 2 of 2 projects |
| Late builds or late test data squeeze testing | Trap | ✓ Seen: JUR-R-010, JUR-R-011, JUR-R-016 | ✓ Seen: TOY-R-005, TOY-R-007, TOY-R-018, TOY-R-019 | Emerging: seen in 2 of 2 projects |
| Known problems raised again and again without action | Trap | ✓ Seen: JUR-R-012, JUR-R-015, JUR-R-021 | ✓ Seen: TOY-R-020 | Emerging: seen in 2 of 2 projects |
| Deferring the data layer until after MVP | Trap | ✓ Seen: JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033 | – Not seen | Single-project lesson: seen in 1 of 2 projects |
| Manual regression with no automation budget | Trap | ✓ Seen: JUR-R-020, JUR-R-026 | – Not seen | Single-project lesson: seen in 1 of 2 projects |
| Sustained extra hours near release | Trap | ✓ Seen: JUR-R-028 | – Not seen | Single-project lesson: seen in 1 of 2 projects |
| Team stayed reachable for the client | Play | ✓ Seen: JUR-R-032 | – Not seen | Single-project lesson: seen in 1 of 2 projects |
| Users hold on to the old ways | Trap | – Not seen | ✓ Seen: TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027 | Single-project lesson: seen in 1 of 2 projects |
| Region-by-region rollout with rehearsed rollback | Play | – Not seen | ✓ Seen: TOY-R-003, TOY-R-024, TOY-R-025 | Single-project lesson: seen in 1 of 2 projects |
| Legacy data messier than estimated | Trap | – Not seen | ✓ Seen: TOY-R-011, TOY-R-014, TOY-R-023, TOY-R-029 | Single-project lesson: seen in 1 of 2 projects |
| Client UAT testers stretched by year-end | Trap | – Not seen | ✓ Seen: TOY-R-021 | Single-project lesson: seen in 1 of 2 projects |

Text alternative:
- Code freeze before cut-over: play and trap; trap in JUR, trap then play in TOY.
- Scope changes go through an impact check: play and trap; trap in JUR, play in TOY.
- Watch real users before writing requirements: play and trap; trap in JUR, play in TOY.
- Client users hands-on early: play, seen in JUR and TOY.
- Status stays green while problems grow: trap, seen in JUR and TOY.
- Late builds or late test data squeeze testing: trap, seen in JUR and TOY.
- Known problems raised again and again without action: trap, seen in JUR and TOY.
- Single-project lessons: 8 in total (4 from JUR, 4 from TOY). Each is seen in one project only.

## 3. Pattern cards

No pattern is Strong: with 2 projects the most any pattern can reach is Emerging.

### Emerging

### Code freeze before cut-over (Play and trap)
- **What it is:** Stop merges a few days before each cut-over so that what ships is what was tested. Trap side: a late change goes into a tested build.
- **Label:** Emerging, seen in 2 of 2 projects (trap in both; play in TOY only). Speaker groups: 3 (QA, Dev, plus one internal group under 3 people pooled, not named).
- **Evidence:** JUR: JUR-R-030, JUR-R-031. TOY: TOY-R-009, TOY-R-012, TOY-R-017.
- **In their words:** "someone merged a 'tiny fix' 2 hrs before go-live" (JUR-R-030); "a merge went in after we'd signed off the build" (TOY-R-009); "Code freeze 3 working days before every cut-over." (TOY-R-012); "we actually tested what shipped for once" (TOY-R-017)
- **Early signal (trap side):** first hint TOY-R-009 (Build); TOY then added the freeze (TOY-R-012). In JUR the first signal JUR-R-030 (Release) was also the damage. Not early: first signal in Build.
- **Differentiator check (play side):** common practice, not a differentiator, provisionally, because the play is seen in TOY (largest known slip). See section 1.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Is a freeze window and a written release checklist already in the plan?

### Scope changes go through an impact check (Play and trap)
- **What it is:** New asks get an estimate, a note of what drops out and client sign-off. Trap side: asks are accepted in the room without an estimate.
- **Label:** Emerging, seen in 2 of 2 projects (trap in JUR, play in TOY). Speaker groups: 4 (Client, Product & BA, Dev, plus one internal group under 3 people pooled, not named).
- **Evidence:** JUR: JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027. TOY: TOY-R-010.
- **In their words:** "Should be pretty similar I'd think." (JUR-R-006); "we said yes to supplier view in the room. nobody estimated it. like, at all" (JUR-R-009); "I stopped counting at 9 things we said yes to in meetings" (JUR-R-027); "client signed off with the impact noted" (TOY-R-010)
- **Early signal (trap side):** first hint JUR-R-006 (Build), damage showed JUR-R-022 (Test, go-live at risk). Not early: first signal in Build. JUR-R-001 (Discovery) fixed the date before scope was known; whether that is an earlier hint is for the PM to judge.
- **Differentiator check (play side):** common practice, not a differentiator, provisionally, because the play is seen in TOY (largest known slip). See section 1.
- **Counter-evidence:** none found. JUR logged 3 change requests (projects.csv row JUR) while JUR-R-027 counts at least 9.
- **What a new PM can check in weeks 1 to 4:** Compare the change log with what was agreed in the last steering and demo.

### Watch real users before writing requirements (Play and trap)
- **What it is:** Spend time with users on their real work before writing requirements. Trap side: requirements stay at headline level because discovery was cut.
- **Label:** Emerging, seen in 2 of 2 projects (trap in JUR, play in TOY). Speaker groups: 2 (Product & BA, Client).
- **Evidence:** JUR: JUR-R-002, JUR-R-025. TOY: TOY-R-002.
- **In their words:** "reqs workshop got cut to half a day. we've got headlines, not details" (JUR-R-002); "found 11 workarounds that aren't written down anywhere" (TOY-R-002)
- **Early signal (trap side):** first hint JUR-R-002 (Discovery), damage showed JUR-R-025 (UAT, issues in work signed off in March). Early. The link between the two is an inference for the PM to judge.
- **Differentiator check (play side):** common practice, not a differentiator, provisionally, because the play is seen in TOY (largest known slip). See section 1.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Was discovery time cut? Has anyone watched users do the real work?

### Client users hands-on early (Play)
- **What it is:** Client users see and try working screens early, through demos or named champions.
- **Label:** Emerging, seen in 2 of 2 projects. Speaker groups: 2 (Client, Dev).
- **Evidence:** JUR: JUR-R-005. TOY: TOY-R-004, TOY-R-006, TOY-R-013, TOY-R-028.
- **In their words:** "the client loved the demo" (JUR-R-005); "We'll put forward one champion per region to test early and bring their colleagues along." (TOY-R-004); "champions kept hypercare quiet" (TOY-R-028)
- **Differentiator check (plays only):** common practice, not a differentiator, because also seen in JUR-R-005 (JUR has the largest budget variance).
- **Counter-evidence:** In JUR the demo was followed straight away by a request for more scope (JUR-R-006). Early demos alone did not protect JUR.
- **What a new PM can check in weeks 1 to 4:** Are named client users testing working screens, and do new asks from demos go through the impact check?

### Status stays green while problems grow (Trap)
- **What it is:** Status reports stay green while the team's own records describe slippage or unlogged risks.
- **Label:** Emerging, seen in 2 of 2 projects. Speaker groups: 4 (Client, Dev, QA, plus one internal group under 3 people pooled, not named).
- **Evidence:** JUR: JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035. TOY: TOY-R-008, TOY-R-019, TOY-R-020.
- **In their words:** "if we only count stuff that's actually done we're ~3 sprints behind" (JUR-R-014); "Two weeks ago this was green." (JUR-R-023); "Green. Sprint goals met. No new risks." (TOY-R-008); "This was not on the risk log." (TOY-R-019)
- **Early signal (traps only):** first hint JUR-R-008 (Build), damage showed JUR-R-023 (Test). Not early: first signal in Build. In TOY the first hint was TOY-R-008 (Build), damage TOY-R-019 (UAT).
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Before sending a status, compare it with the last retro and triage notes, and count only work that is actually done.

### Late builds or late test data squeeze testing (Trap)
- **What it is:** Builds or test data arrive late, so test cycles start late and get squeezed.
- **Label:** Emerging, seen in 2 of 2 projects. Speaker groups: 3 (QA, Dev, plus one internal group under 3 people pooled, not named).
- **Evidence:** JUR: JUR-R-010, JUR-R-011, JUR-R-016. TOY: TOY-R-005, TOY-R-007, TOY-R-018, TOY-R-019.
- **In their words:** "build landed at 7pm the night before sprint review" (JUR-R-010); "we're basically clicking around and hoping" (JUR-R-016); "test cycle started late again, data dump came weds not mon" (TOY-R-007); "UAT start delayed 3 wks waiting on test data." (TOY-R-019)
- **Early signal (traps only):** first hint TOY-R-005 (Build), damage showed TOY-R-019 (UAT). Not early: first signal in Build. In JUR the first hint was JUR-R-010 (Build), damage JUR-R-016 (Build).
- **Counter-evidence:** JUR-R-011 gives a cause in JUR: the screens kept changing, linked to the scope pattern.
- **What a new PM can check in weeks 1 to 4:** Agree the day builds and test data reach testing each sprint, and log every miss.

### Known problems raised again and again without action (Trap)
- **What it is:** The same problem comes up sprint after sprint, but no one tracks it to a fix or logs it as a risk.
- **Label:** Emerging, seen in 2 of 2 projects. Speaker groups: 3 (Product & BA, QA, plus one internal group under 3 people pooled, not named).
- **Evidence:** JUR: JUR-R-012, JUR-R-015, JUR-R-021. TOY: TOY-R-020.
- **In their words:** "is anyone tracking these actions?" (JUR-R-015); "same 3 actions on the board as last month" (JUR-R-021); "we mentioned the extract delays every single sprint. just never called it a risk" (TOY-R-020)
- **Early signal (traps only):** first hint JUR-R-015 (Build), damage showed JUR-R-021 (Test). Not early: first signal in Build. In TOY the problem was first raised at TOY-R-005 (Build) and recognised only at TOY-R-020 (UAT).
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Read the last three retros. Any item that appears twice goes on the risk log with an owner.

## 4. Single-project lessons

Within one project, speakers are reported only as Internal team or Client.

### Deferring the data layer until after MVP (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Internal team.
- **Evidence:** JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033.
- **In their words:** "Group agreed to 'revisit after MVP'." (JUR-R-003); "'refactor later' cost way more than doing it right would have" (JUR-R-033)
- **Early signal:** first hint JUR-R-003 (Design), damage JUR-R-024 (Test, new features paused for 3 sprints). Early.
- **Counter-evidence:** none found.

### Manual regression with no automation budget (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Internal team.
- **Evidence:** JUR-R-020, JUR-R-026.
- **In their words:** "regression is all manual and takes longer than the sprint does" (JUR-R-020); "never any budget for automation" (JUR-R-026)
- **Early signal:** first hint JUR-R-020 (Test), damage JUR-R-026 (UAT). Not early.
- **Counter-evidence:** none found.

### Sustained extra hours near release (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Internal team.
- **Evidence:** JUR-R-028.
- **In their words:** "third weekend in a row on this" (JUR-R-028); "silly mistakes are creeping in" (JUR-R-028)
- **Early signal:** first signal JUR-R-028 (Release). Not early.
- **Counter-evidence:** none found.

### Team stayed reachable for the client (Play, JUR)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Client.
- **Evidence:** JUR-R-032.
- **In their words:** "the team never stopped picking up the phone" (JUR-R-032)
- **Differentiator check:** common practice, not a differentiator, because it is seen in JUR (largest budget variance).
- **Counter-evidence:** "I need to understand how we got here this quickly." (JUR-R-023)

### Users hold on to the old ways (Trap, TOY)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Client, Internal team.
- **Evidence:** TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027.
- **In their words:** "They won't give those up without a fight." (TOY-R-001); "half the worry was about training time, not the system" (TOY-R-016); "people needed a refresher after go-live, not just before" (TOY-R-027)
- **Early signal:** first hint TOY-R-001 (Discovery), damage TOY-R-026 (Hypercare, people keeping their own spreadsheets). Early.
- **Counter-evidence:** "Even the sceptics admit search is quicker." (TOY-R-013)

### Region-by-region rollout with rehearsed rollback (Play, TOY)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Internal team.
- **Evidence:** TOY-R-003, TOY-R-024, TOY-R-025.
- **In their words:** "Slower, but we can step back if a region struggles." (TOY-R-003); "Rollback rehearsed twice before region 3 cutover." (TOY-R-024)
- **Differentiator check:** common practice, not a differentiator, provisionally (TOY is the largest known slip; see section 1).
- **Counter-evidence:** none found.

### Legacy data messier than estimated (Trap, TOY)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Internal team.
- **Evidence:** TOY-R-011, TOY-R-014, TOY-R-023, TOY-R-029.
- **In their words:** "data mapping took 2x the estimate" (TOY-R-014); "4 in prod, all edge cases in historical data pre-2012" (TOY-R-029)
- **Early signal:** first hint TOY-R-011 (Build), damage TOY-R-029 (Hypercare; escaped defects 4, projects.csv row TOY). Not early.
- **Counter-evidence:** none found.

### Client UAT testers stretched by year-end (Trap, TOY)
- **Label:** Single-project lesson, seen in 1 of 2 projects. Speakers: Client.
- **Evidence:** TOY-R-021.
- **In their words:** "our UAT testers are stretched with year-end so we've only got half days from them until mid-Dec" (TOY-R-021)
- **Early signal:** first signal TOY-R-021 (UAT). Not early.
- **Counter-evidence:** none found.

## 5. Conflicts between closure reports and records
Only JUR has a closure report. TOY has none, so TOY claims cannot be checked against a report.

| Closure report says | Records show | IDs |
|---|---|---|
| JUR report line 19: actual go-live 2025-10-17. | projects.csv row JUR has actual_golive blank. The record dated 2025-10-17 says the project went live, which matches the report, but the blank in projects.csv is reported as found and no slip is computed. | JUR-R-029 |
| JUR report lines 11 and 36: timelines affected by *evolving business requirements*. | Additions were accepted in meetings with no estimate, and a data layer was deferred by choice in Design. | JUR-R-003, JUR-R-009, JUR-R-024, JUR-R-027 |
| JUR report line 24: 3 change requests logged (also projects.csv row JUR). | A team member counted at least 9 things agreed in meetings. | JUR-R-027 |
| JUR report line 31: *Rapid early progress and strong initial client engagement*. | Counting only done work, the team was about 3 sprints behind in Build, and work signed off in March was failing in UAT. | JUR-R-014, JUR-R-025 |
| JUR report line 37: technical foundations *required additional investment mid-project*. | The data layer was proposed in Design and deferred; the team says it should have been done in January. | JUR-R-003, JUR-R-024 |
| JUR report: does not mention status reporting or the release-day incident. | Status stayed green while the team reported being behind; a late merge broke single sign-on on go-live day. | JUR-R-013, JUR-R-014, JUR-R-035, JUR-R-030 |

JUR report line 32 (team remained responsive) is supported by JUR-R-032. No pattern rests on a closure report alone, so no claim carries the tag reported, not corroborated.

## 6. Review section (PM to complete)
**Inputs used:** projects.csv (2 rows), records.csv (65 records: JUR 35, TOY 30), 1 closure report (JUR). No closure report for TOY.

**Inputs missing or flawed:** (from check_inputs.py, 8 findings)
- BLANK projects row JUR: actual_golive. JUR go-live slip is unknown; the largest-slip result in section 1 is therefore based on TOY alone.
- BLANK projects row JUR: prod_defects_escaped
- BLANK projects row TOY: client_csat_5pt (TOY-R-030 says the client postponed the survey)
- CONFLICT projects row TOY: role counts add to 7, team_size is 9. Not corrected. The role counts were used for the privacy check; which figure is right is unknown.
- BLANK JUR-R-035: date (phase is Hypercare)
- BLANK TOY-R-005: record_type (tagged by text)
- DATE NOT YYYY-MM-DD TOY-R-023: '12-Dec-25' (reported as found)
- BLANK TOY-R-023: record_type (tagged by text)
- Not a script finding: no closure report for TOY.
- Privacy notes (not findings): in both projects some role groups have under 3 people (see script_output.txt). Pooled across the 2 projects from the role counts: Product & BA 4, Dev 6, QA 4, and one further internal group 2. That group is under 3 even when pooled, so it is never named in this draft. If TOY's 2 unexplained team members belong to it, that may change; the PM should check.

**Quotes relied on:** JUR-R-002, JUR-R-003, JUR-R-005, JUR-R-006, JUR-R-009, JUR-R-010, JUR-R-014, JUR-R-015, JUR-R-016, JUR-R-020, JUR-R-021, JUR-R-023, JUR-R-026, JUR-R-027, JUR-R-028, JUR-R-029, JUR-R-030, JUR-R-032, JUR-R-033, TOY-R-001, TOY-R-002, TOY-R-003, TOY-R-004, TOY-R-007, TOY-R-008, TOY-R-009, TOY-R-010, TOY-R-012, TOY-R-013, TOY-R-014, TOY-R-016, TOY-R-017, TOY-R-019, TOY-R-020, TOY-R-021, TOY-R-024, TOY-R-027, TOY-R-028, TOY-R-029.

**Context or unknown:**
- JUR go-live slip, JUR escaped defects and TOY CSAT are unknown (blank).
- TOY team size is unknown: 9 in team_size, 7 by role counts (projects.csv row TOY).
- Records tagged but not placed in a pattern: JUR-R-001 (fixed date set in Discovery), JUR-R-029 (go-live record), JUR-R-034 (new rule for demo builds, a fix for the late-build trap), TOY-R-022 (client accepts new go-live date), TOY-R-030 (closure, no survey).
- Links between a first hint and later damage are the drafter's reading of the records, not stated as cause in the data.
- No industry benchmark was used.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Code freeze before cut-over | Emerging (2 of 2), play and trap | | |
| Scope changes go through an impact check | Emerging (2 of 2), play and trap | | |
| Watch real users before writing requirements | Emerging (2 of 2), play and trap | | |
| Client users hands-on early | Emerging (2 of 2), common practice, not a differentiator | | |
| Status stays green while problems grow | Emerging (2 of 2) | | |
| Late builds or late test data squeeze testing | Emerging (2 of 2) | | |
| Known problems raised again and again without action | Emerging (2 of 2) | | |
| Deferring the data layer until after MVP | Single-project lesson (JUR) | | |
| Manual regression with no automation budget | Single-project lesson (JUR) | | |
| Sustained extra hours near release | Single-project lesson (JUR) | | |
| Team stayed reachable for the client | Single-project lesson (JUR) | | |
| Users hold on to the old ways | Single-project lesson (TOY) | | |
| Region-by-region rollout with rehearsed rollback | Single-project lesson (TOY) | | |
| Legacy data messier than estimated | Single-project lesson (TOY) | | |
| Client UAT testers stretched by year-end | Single-project lesson (TOY) | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
