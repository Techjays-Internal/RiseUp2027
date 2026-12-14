> SYNTHETIC DATA: illustration only, not evidence.

# Plays and traps: draft for PM review

Data used: projects.csv, records.csv, APL_apollo_13_closure_report.md, AVG_avengers_closure_report.md, JUR_jurassic_park_closure_report.md. Run date: 2026-12-17. Projects: 3. Records: 98.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|---|
| APL | 3 | +26, +6.2% | 6 | 41 | 3 | 4.4 | projects.csv row APL |
| AVG | 28 | +58, +9.5% | 9 | 63 | 7 | 3.9 | projects.csv row AVG |
| JUR | 109 | +132, +34.7% | 3 | 118 | unknown (blank) | 2.8 | projects.csv row JUR |

Largest go-live slip: JUR (109 days, projects.csv row JUR). Largest budget variance: JUR (+34.7%, projects.csv row JUR).
Figures are from baselines.py, used as reported. The differentiator check runs, because all 3 projects have both figures.

## 2. Evidence matrix
Symbols: ✓ seen, – not seen. Play = helped. Trap = hurt. For "Play and trap" rows, each cell says which side the project shows.

| Pattern | Type | APL | AVG | JUR | Label |
|---|---|---|---|---|---|
| Pin down requirements with real cases and worked examples | Play and trap | ✓ Seen (both): APL-R-002, APL-R-029, APL-R-030 | ✓ Seen (both): AVG-R-005, AVG-R-006 | ✓ Seen (trap): JUR-R-002 | Strong: seen in 3 of 3 projects |
| Every scope change gets an impact note and a sign-off | Play and trap | ✓ Seen (play): APL-R-012, APL-R-013 | ✓ Seen (both): AVG-R-013, AVG-R-022, AVG-R-023 | ✓ Seen (trap): JUR-R-001, JUR-R-006, JUR-R-007, JUR-R-009, JUR-R-011, JUR-R-018, JUR-R-019, JUR-R-027, JUR-R-029 | Strong: seen in 3 of 3 projects |
| Status that reflects finished, checked work | Play and trap | ✓ Seen (play): APL-R-020, APL-R-021, APL-R-022 | ✓ Seen (play): AVG-R-015 | ✓ Seen (trap): JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035 | Strong: seen in 3 of 3 projects |
| Release-day controls: checklist and freeze | Play and trap | ✓ Seen (trap): APL-R-023, APL-R-028 | ✓ Seen (play): AVG-R-028 | ✓ Seen (trap): JUR-R-030, JUR-R-031 | Strong: seen in 3 of 3 projects |
| Test against production-like environments and data | Play and trap | ✓ Seen (trap): APL-R-011, APL-R-024 | ✓ Seen (both): AVG-R-008, AVG-R-009, AVG-R-011, AVG-R-024 | – Not seen | Emerging: seen in 2 of 3 projects |
| Show the client working software early | Play | ✓ Seen: APL-R-001, APL-R-007 | – Not seen | ✓ Seen: JUR-R-005 | Emerging: seen in 2 of 3 projects |
| Prove the risky technical foundation during Design | Play and trap | ✓ Seen (play): APL-R-003, APL-R-004 | – Not seen | ✓ Seen (trap): JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033 | Emerging: seen in 2 of 3 projects |
| One named owner for each integration and outside dependency | Play and trap | ✓ Seen (play): APL-R-009, APL-R-010 | ✓ Seen (both): AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-027, AVG-R-029, AVG-R-030 | – Not seen | Emerging: seen in 2 of 3 projects |
| Give testers the work early, with time to test | Play and trap | ✓ Seen (play): APL-R-005 | – Not seen | ✓ Seen (trap): JUR-R-010, JUR-R-012, JUR-R-016, JUR-R-025, JUR-R-034 | Emerging: seen in 2 of 3 projects |
| Regression testing done mostly by hand | Trap | ✓ Seen: APL-R-014 | – Not seen | ✓ Seen: JUR-R-020, JUR-R-026 | Emerging: seen in 2 of 3 projects |
| Single-project lessons (11 cards, section 4) | Mixed | ✓ Seen: 4 lessons | ✓ Seen: 4 lessons | ✓ Seen: 3 lessons | Single-project lesson |

Text alternative:
- Pin down requirements with real cases: play and trap, seen in APL, AVG and JUR.
- Scope change sign-off: play and trap, seen in APL, AVG and JUR.
- Status that reflects checked work: play and trap, seen in APL, AVG and JUR.
- Release-day controls: play and trap, seen in APL, AVG and JUR.
- Production-like environments and data: play and trap, seen in APL and AVG.
- Show the client working software early: play, seen in APL and JUR.
- Prove the risky foundation during Design: play and trap, seen in APL and JUR.
- One owner per integration: play and trap, seen in APL and AVG.
- Give testers the work early: play and trap, seen in APL and JUR.
- Regression mostly by hand: trap, seen in APL and JUR.

## 3. Pattern cards

### Pin down requirements with real cases and worked examples (Play and trap)
- **What it is:** walk through real cases and write worked examples before building; thin or missing acceptance criteria come back as rework or escaped defects.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 3 (Product & BA, Dev, QA). Play side: APL, AVG. Trap side: AVG, APL, JUR.
- **Evidence:** APL-R-002, APL-R-029, APL-R-030; AVG-R-005, AVG-R-006; JUR-R-002
- **In their words:** "went through 3 real refund cases start to finish before writing any stories" (APL-R-002); "adding worked examples to every AC from now on" (AVG-R-006); "we've got headlines, not details" (JUR-R-002)
- **Early signal:** first hint JUR-R-002 (Discovery); damage showed AVG-R-005 (Build) and APL-R-029 (Hypercare). Early.
- **Differentiator check:** passes. The play side is not seen in JUR.
- **Counter-evidence:** none against the pattern. Tension: the client asked for less written spec, "rather see something we can click on by end of month than get another 40 page spec" (APL-R-001).
- **What a new PM can check in weeks 1 to 4:** has the team walked through at least 3 real cases with the client? Does every story, including small ones like exports, have a worked example?

### Every scope change gets an impact note and a sign-off (Play and trap)
- **What it is:** each new request gets a short note on effort, date risk and what drops out, and a client sign-off, before it enters the backlog.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 4 (Client, Product & BA, Delivery Manager/Architect, Dev). Play side: APL, AVG (late). Trap side: AVG, JUR.
- **Evidence:** APL-R-012, APL-R-013; AVG-R-013, AVG-R-022, AVG-R-023; JUR-R-001, JUR-R-006, JUR-R-007, JUR-R-009, JUR-R-011, JUR-R-018, JUR-R-019, JUR-R-027, JUR-R-029
- **In their words:** "every CR gets a short impact note (effort / date risk / what drops out)" (APL-R-013); "we said yes to supplier view in the room. nobody estimated it" (JUR-R-009); "the log says 3 CRs. I stopped counting at 9 things we said yes to in meetings" (JUR-R-027)
- **Early signal:** first hint JUR-R-001 (Discovery), a fixed date set before scope was known; this reading is a judgment for the PM. First explicit request JUR-R-006 (Build). Damage showed JUR-R-027 (UAT). Early, if the PM accepts JUR-R-001 as the hint; otherwise first signal in Build.
- **Differentiator check:** passes. JUR logged requests without an impact note (JUR-R-019).
- **Counter-evidence:** logged change requests do not track real change: APL 6, AVG 9, JUR 3 (projects.csv rows APL, AVG, JUR), while JUR-R-027 counts at least 9. AVG brought in its form only after 1 Sep (AVG-R-023) and still slipped 28 days (projects.csv row AVG).
- **What a new PM can check in weeks 1 to 4:** is there a change form with an impact note and a sign-off line? Are any changes reaching developers directly, outside the backlog?

### Status that reflects finished, checked work (Play and trap)
- **What it is:** report status from work that is done and tested, raise Amber or Red early, and correct the client when dates differ.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 3 (Client, Delivery Manager/Architect, Dev). Play side: APL, AVG. Trap side: JUR.
- **Evidence:** APL-R-020, APL-R-021, APL-R-022; AVG-R-015; JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035
- **In their words:** "Replied to sponsor so the board pack can be corrected." (APL-R-022); "if we only count stuff that's actually done we're ~3 sprints behind" (JUR-R-014); "Two weeks ago this was green. I need to understand how we got here this quickly." (JUR-R-023); "A green status should mean someone checked. Ours meant nobody had asked." (JUR-R-035)
- **Early signal:** first hint JUR-R-008 (Build); damage showed JUR-R-023 (Test). Not early: first signal in Build.
- **Differentiator check:** passes. JUR reported Green while behind (JUR-R-013, JUR-R-014).
- **Counter-evidence:** none against. Note: the JUR client still valued that "the team never stopped picking up the phone" (JUR-R-032), so being reachable did not make up for late bad news.
- **What a new PM can check in weeks 1 to 4:** does the status count only finished and tested work? Does the team's own view of progress match the status deck?

### Release-day controls: checklist and freeze (Play and trap)
- **What it is:** use a cutover checklist, freeze code before go-live and rehearse on current data.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 3 (Delivery Manager/Architect, Dev, QA). Play side: AVG. Trap side: APL, JUR.
- **Evidence:** APL-R-023, APL-R-028; AVG-R-028; JUR-R-030, JUR-R-031
- **In their words:** "the cutover checklist we borrowed from another team = gold" (AVG-R-028); "should've been on the checklist from day 1" (APL-R-028); "someone merged a 'tiny fix' 2 hrs before go-live" (JUR-R-030)
- **Early signal:** first hint APL-R-023 and JUR-R-030 (Release); damage showed in the same records. Not early: first signal in Release.
- **Differentiator check:** passes. The play side is not seen in JUR.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** is there a cutover checklist and a code freeze rule in the release plan from day 1?

**Emerging patterns**

### Test against production-like environments and data (Play and trap)
- **What it is:** keep local, test and staging environments matched, and test with real stubs and realistic data, not friendly mocks.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Dev, QA). Play side: AVG. Trap side: APL, AVG.
- **Evidence:** APL-R-011, APL-R-024; AVG-R-008, AVG-R-009, AVG-R-011, AVG-R-024
- **In their words:** "the mocks were way too nice to us lol" (APL-R-011); "all our dry runs were on a snapshot thats 3 months old" (APL-R-024); "pinning all versions in the environment config so local = QA = staging" (AVG-R-011)
- **Early signal:** first hint APL-R-011 (Build); damage showed APL-R-024 (Release). Not early: first signal in Build.
- **Differentiator check:** passes. The play side is not seen in JUR.
- **Counter-evidence:** none against. Tagging note: "no stable test env" (JUR-R-021) is tagged to retro follow-through. If the PM counts it, this pattern becomes Strong.
- **What a new PM can check in weeks 1 to 4:** when was staging last refreshed from masked production? Do all environments run the same versions?

### Show the client working software early (Play)
- **What it is:** give the client something to click on in the first weeks instead of long documents.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Client, Dev).
- **Evidence:** APL-R-001, APL-R-007; JUR-R-005
- **In their words:** "Today's walkthrough was the first time I could actually picture my team using this." (APL-R-007); "crazy velocity this sprint and the client loved the demo" (JUR-R-005)
- **Differentiator check:** common practice, not a differentiator, because also seen in JUR, the project with the largest slip and budget variance.
- **Counter-evidence:** in JUR an early demo drew a large new request, "Could we get the supplier view in as well?" (JUR-R-006).
- **What a new PM can check in weeks 1 to 4:** pair each demo with the scope change sign-off above.

### Prove the risky technical foundation during Design (Play and trap)
- **What it is:** run a short spike on the riskiest part before committing; do not defer the foundation until after a first release.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Delivery Manager/Architect, Dev). Play side: APL. Trap side: JUR.
- **Evidence:** APL-R-003, APL-R-004; JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033
- **In their words:** "spike was worth it" (APL-R-004); "Group agreed to 'revisit after MVP'." (JUR-R-003); "Should've done this in January." (JUR-R-024)
- **Early signal:** first hint JUR-R-003 (Design); damage showed JUR-R-017 (Build) and JUR-R-024 (Test). Early.
- **Differentiator check:** passes. JUR deferred the foundation (JUR-R-004).
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** which design risks were deferred? Is there a dated spike for the riskiest one?

### One named owner for each integration and outside dependency (Play and trap)
- **What it is:** name who owns each outside system and each join between teams from week 1, with a target date.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 5 (Client, Product & BA, Dev, QA, Delivery Manager/Architect). Play side: APL, AVG (late). Trap side: AVG.
- **Evidence:** APL-R-009, APL-R-010; AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-027, AVG-R-029, AVG-R-030
- **In their words:** "3 owners still TBC which is... not great" (AVG-R-001); "it's nobody's actual job to check the bits fit together" (AVG-R-012); "ping-pong defects down from 14 to 3 in 2 wks" (AVG-R-021); "name an integration lead in week 1, even part time" (AVG-R-030)
- **Early signal:** first hint AVG-R-001 (Discovery); damage showed AVG-R-019 (Test) and AVG-R-029 (Hypercare). Early.
- **Differentiator check:** passes. Not seen in JUR.
- **Counter-evidence:** in APL an owner and date were agreed (APL-R-009), yet the date still slipped, "realistically end of next week" (APL-R-010).
- **What a new PM can check in weeks 1 to 4:** does every system the product touches have a named owner and contact? Who owns defects at the joins?

### Give testers the work early, with time to test (Play and trap)
- **What it is:** testers join refinement from the start and get builds early enough to test before a demo.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 3 (QA, Delivery Manager/Architect, Client). Play side: APL. Trap side: JUR.
- **Evidence:** APL-R-005; JUR-R-010, JUR-R-012, JUR-R-016, JUR-R-025, JUR-R-034
- **In their words:** "we write test cases with the story instead of after" (APL-R-005); "we're basically clicking around and hoping" (JUR-R-016); "Our testers keep finding issues in things that were signed off as done back in March." (JUR-R-025)
- **Early signal:** first hint JUR-R-010 (Build); damage showed JUR-R-025 (UAT). Not early: first signal in Build.
- **Differentiator check:** passes, PM to confirm. In JUR the play appears only as an action that was not followed (JUR-R-012) and as a commitment made at closure (JUR-R-034).
- **Counter-evidence:** "hard to hand over early when the thing keeps moving" (JUR-R-011): late builds were partly caused by scope churn.
- **What a new PM can check in weeks 1 to 4:** are testers in refinement? On what day of the sprint do builds reach test?

### Regression testing done mostly by hand (Trap)
- **What it is:** when regression is manual, each change or refactor means a long retest that does not fit the window.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 1 (QA), one group only.
- **Evidence:** APL-R-014; JUR-R-020, JUR-R-026
- **In their words:** "manual bit still takes 2 full days, tight vs the release window" (APL-R-014); "regression is all manual and takes longer than the sprint does" (JUR-R-020); "never any budget for automation" (JUR-R-026)
- **Early signal:** first hint APL-R-014 and JUR-R-020 (Test); damage showed JUR-R-026 (UAT). Not early: first signal in Test.
- **Counter-evidence:** none found. APL at about 70% automated still found it tight (APL-R-014).
- **What a new PM can check in weeks 1 to 4:** is automation in the budget? How long does a full regression run take today?

## 4. Single-project lessons
Each is seen in 1 of 3 projects.

### Run incidents with one lead and a blameless write-up (Play), APL
- **Evidence:** APL-R-025, APL-R-026, APL-R-027, APL-R-031. Speaker groups: 4.
- **In their words:** "Focus on what the process let through, not who ran the script." (APL-R-026); "We knew what was going on before we had to chase anyone." (APL-R-027)
- **Differentiator check:** passes. Not seen in JUR.
- **Check:** is there an incident role plan before the first release?

### Agree a severity rule for anything that touches money (Play and trap), APL
- **Evidence:** APL-R-015, APL-R-016, APL-R-017. Speaker groups: 2.
- **In their words:** "if it touches money it's High, no debate" (APL-R-017)
- **Early signal:** first hint APL-R-015 (Test). Not early.
- **Differentiator check:** passes.

### Spread code review across the team (Play and trap), APL
- **Evidence:** APL-R-006, APL-R-008. Speaker groups: 2.
- **In their words:** "PRs sitting 2-3 days waiting for review" (APL-R-006); "any two devs can approve, no single bottleneck" (APL-R-008)
- **Early signal:** first hint APL-R-006 (Build). Not early.
- **Differentiator check:** passes.

### Plan for reduced client tester time in UAT (Play), APL
- **Evidence:** APL-R-018, APL-R-019. Speaker groups: 2.
- **In their words:** "UAT window extended by 3 days to cover reduced client tester capacity over month-end." (APL-R-019)
- **Differentiator check:** passes.

### Tell the client which environment they are looking at (Play and trap), AVG
- **Evidence:** AVG-R-014, AVG-R-016, AVG-R-017, AVG-R-018. Speaker groups: 3.
- **In their words:** "slowness was the env not the app" (AVG-R-016); "Lost 3 days to a scare we didn't need." (AVG-R-018)
- **Early signal:** first hint AVG-R-014 (Build). Not early.
- **Differentiator check:** passes.

### Contract-first integration specs (Play and trap), AVG
- **Evidence:** AVG-R-003, AVG-R-004, AVG-R-025, AVG-R-026. Speaker groups: 3.
- **In their words:** "identity spec still says DRAFT at the top. we're building against it anyway." (AVG-R-004); "Contract-first only works if everyone sticks to the contract." (AVG-R-026)
- **Early signal:** first hint AVG-R-004 (Design); damage showed AVG-R-025 (UAT). Early.
- **Differentiator check:** passes.
- **Counter-evidence:** the play did not prevent the breach (AVG-R-026).

### Pair front-end and back-end work (Play), AVG
- **Evidence:** AVG-R-007. Speaker groups: 1, one group only.
- **In their words:** "roughly halved the rework" (AVG-R-007)
- **Differentiator check:** passes.

### Document shared test tools for new joiners (Play), AVG
- **Evidence:** AVG-R-031 (record_type blank, tagged by text). Speaker groups: 1, one group only.
- **In their words:** "would've saved the new joiners a week back in june" (AVG-R-031)
- **Differentiator check:** passes.

### Follow through on retro actions (Trap), JUR
- **Evidence:** JUR-R-015, JUR-R-021. Speaker groups: 2.
- **In their words:** "is anyone tracking these actions?" (JUR-R-015); "we just copy them across each time" (JUR-R-021)
- **Early signal:** first hint JUR-R-015 (Build). Not early.

### Sustained weekend work before release (Trap), JUR
- **Evidence:** JUR-R-028. Speaker groups: 1, one group only.
- **In their words:** "silly mistakes are creeping in" (JUR-R-028)
- **Early signal:** first hint JUR-R-028 (Release). Not early.

### Stay reachable for the client when things go wrong (Play), JUR
- **Evidence:** JUR-R-032. Speaker groups: 1, one group only.
- **In their words:** "the team never stopped picking up the phone. That did count for something." (JUR-R-032)
- **Differentiator check:** common practice, not a differentiator, because it is seen in JUR, the project with the largest slip and budget variance.

## 5. Conflicts between closure reports and records
| Closure report says | Records show | IDs |
|---|---|---|
| AVG report line 31: "Contract-first API specifications" went well | The team built against a draft spec, and the identity side changed token expiry without notice, which locked out UAT testers | AVG-R-004, AVG-R-025, AVG-R-026 |
| AVG report line 11: "Delays came mainly from dependencies on partner teams." | Partly supported (AVG-R-010, AVG-R-027). Records also show own-side causes: an unclear story, changes outside the backlog, added fields, and no integration lead until month 5 | AVG-R-005, AVG-R-013, AVG-R-022, AVG-R-030 |
| JUR report lines 11 and 36: timelines affected by "evolving business requirements" | Requests were accepted without estimate or change request. The log says 3 (projects.csv row JUR), the records count at least 9. Records also show late builds and Green status while behind, which the report does not mention | JUR-R-009, JUR-R-019, JUR-R-027, JUR-R-010, JUR-R-013, JUR-R-014 |
| JUR report line 37: "Technical foundations required additional investment mid-project." | The data layer was proposed in Design and deferred by choice | JUR-R-003, JUR-R-004, JUR-R-024 |
| JUR report line 31: "Rapid early progress" | Early speed is supported (JUR-R-005), but by April the team counted about 3 sprints behind on finished work | JUR-R-005, JUR-R-014 |
| JUR report: no mention of the release-day incident | A late change broke single sign-on on go-live day | JUR-R-030, JUR-R-031 |
| APL report lines 31 to 38 | No conflicts found. Each item is supported by records | APL-R-002, APL-R-003, APL-R-004, APL-R-007, APL-R-024, APL-R-025, APL-R-026, APL-R-029, APL-R-030 |

No claim was found only in a closure report, so no card carries the tag "reported, not corroborated".

## 6. Review section (PM to complete)
**Inputs used:** projects.csv (3 rows), records.csv (98 records: APL 32, AVG 31, JUR 35), 3 closure reports. Scripts check_inputs.py and baselines.py were run; exact output is in script_output.txt.

**Inputs missing or flawed:**
- BLANK projects row JUR: prod_defects_escaped (shown as unknown in the baselines).
- DATE NOT YYYY-MM-DD APL-R-016: '13/06/2025' (reported as found, not corrected).
- BLANK APL-R-016: record_type (tagged by text).
- BLANK AVG-R-031: record_type (tagged by text).
- BLANK JUR-R-035: date (phase Hypercare used).
- GAP AVG: no 'Client steering' records.
- PRIVACY: in APL, AVG and JUR, 3 role groups are under 3 people, so within a project only "Internal team" and "Client" are used. Pooled groups (Product & BA 6, Dev 11, QA 6, Delivery Manager/Architect 4) may be named.

**Quotes relied on:** APL-R-001, APL-R-002, APL-R-004, APL-R-005, APL-R-006, APL-R-007, APL-R-008, APL-R-010, APL-R-011, APL-R-013, APL-R-014, APL-R-017, APL-R-019, APL-R-022, APL-R-024, APL-R-026, APL-R-027, APL-R-028; AVG-R-001, AVG-R-004, AVG-R-006, AVG-R-007, AVG-R-011, AVG-R-012, AVG-R-016, AVG-R-018, AVG-R-021, AVG-R-026, AVG-R-028, AVG-R-030, AVG-R-031; JUR-R-002, JUR-R-003, JUR-R-005, JUR-R-006, JUR-R-009, JUR-R-011, JUR-R-014, JUR-R-015, JUR-R-016, JUR-R-020, JUR-R-021, JUR-R-023, JUR-R-024, JUR-R-025, JUR-R-026, JUR-R-027, JUR-R-028, JUR-R-030, JUR-R-032, JUR-R-035.

**Context or unknown:**
- JUR escaped defects: unknown (blank in projects.csv row JUR). This does not affect the differentiator check, which uses slip and budget only, so no flag is provisional.
- Why AVG has no client steering records: unknown.
- Tagging judgments for the PM: JUR-R-001 read as the first hint of the scope trap; JUR-R-021 tagged to retro follow-through, not environments; APL-R-032 (handover signed) has no card.
- The closure reports cite "synthetic_projects.csv" and "synthetic_records.csv"; the files supplied are named projects.csv and records.csv. Context only.
- With 3 projects, Strong means all projects. Every label is a hypothesis, not a rule.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Pin down requirements with real cases and worked examples | Strong, 3 of 3 | | |
| Every scope change gets an impact note and a sign-off | Strong, 3 of 3 | | |
| Status that reflects finished, checked work | Strong, 3 of 3 | | |
| Release-day controls: checklist and freeze | Strong, 3 of 3 | | |
| Test against production-like environments and data | Emerging, 2 of 3 | | |
| Show the client working software early | Emerging, 2 of 3 | | |
| Prove the risky technical foundation during Design | Emerging, 2 of 3 | | |
| One named owner for each integration and outside dependency | Emerging, 2 of 3 | | |
| Give testers the work early, with time to test | Emerging, 2 of 3 | | |
| Regression testing done mostly by hand | Emerging, 2 of 3 | | |
| Run incidents with one lead and a blameless write-up | Single-project lesson | | |
| Agree a severity rule for anything that touches money | Single-project lesson | | |
| Spread code review across the team | Single-project lesson | | |
| Plan for reduced client tester time in UAT | Single-project lesson | | |
| Tell the client which environment they are looking at | Single-project lesson | | |
| Contract-first integration specs | Single-project lesson | | |
| Pair front-end and back-end work | Single-project lesson | | |
| Document shared test tools for new joiners | Single-project lesson | | |
| Follow through on retro actions | Single-project lesson | | |
| Sustained weekend work before release | Single-project lesson | | |
| Stay reachable for the client when things go wrong | Single-project lesson | | |

Reviewed by: ________ (role, not name) Date: ________
