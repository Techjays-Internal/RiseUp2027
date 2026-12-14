> SYNTHETIC DATA: illustration only, not evidence.

# Plays and traps: draft for PM review

Data used: projects.csv, records.csv, APL_apollo_13_closure_report.md, AVG_avengers_closure_report.md, JUR_jurassic_park_closure_report.md. Run date: 2026-12-17. Projects: 3. Records: 98.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

These patterns are hypotheses for a new PM to check, not proven rules. Both scripts were run with code execution; their exact output is saved in script_output.txt. With only 3 projects, Strong means seen in all 3, and every Strong play is also seen in JUR, so it cannot pass the differentiator check.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|
| APL | 3 | +26, +6.2% | 41 | 3 | 4.4 | projects.csv row APL |
| AVG | 28 | +58, +9.5% | 63 | 7 | 3.9 | projects.csv row AVG |
| JUR | 109 | +132, +34.7% | 118 | unknown (blank) | 2.8 | projects.csv row JUR |

Change requests logged: APL 6 (projects.csv row APL), AVG 9 (projects.csv row AVG), JUR 3 (projects.csv row JUR).

Largest go-live slip: JUR (109 days, projects.csv row JUR). Largest budget variance: JUR (+34.7%, projects.csv row JUR).

## 2. Evidence matrix
Symbols: ✓ seen, – not seen. Play = helped. Trap = hurt.
| Pattern | Type | APL | AVG | JUR | Label |
|---|---|---|---|---|---|
| Quick, open updates to the client when things go wrong | Play | ✓ Seen: APL-R-022, APL-R-027 | ✓ Seen: AVG-R-017 | ✓ Seen: JUR-R-032 | Strong: seen in 3 of 3 projects |
| Test environments and data that do not match production | Trap | ✓ Seen: APL-R-011, APL-R-024, APL-R-028 | ✓ Seen: AVG-R-009, AVG-R-011, AVG-R-016, AVG-R-018 | ✓ Seen: JUR-R-021 | Strong: seen in 3 of 3 projects |
| Requirements left as headlines | Trap | ✓ Seen: APL-R-029, APL-R-030 | ✓ Seen: AVG-R-005, AVG-R-006 | ✓ Seen: JUR-R-002 | Strong: seen in 3 of 3 projects |
| Walk through real cases before writing stories | Play | ✓ Seen: APL-R-002 | ✓ Seen: AVG-R-006 | – Not seen | Emerging: seen in 2 of 3 projects |
| Impact note and client sign-off for every change | Play | ✓ Seen: APL-R-012, APL-R-013 | ✓ Seen: AVG-R-023 | – Not seen | Emerging: seen in 2 of 3 projects |
| Prove the risky technical part in Design | Play | ✓ Seen: APL-R-003, APL-R-004 | ✓ Seen: AVG-R-003 | – Not seen | Emerging: seen in 2 of 3 projects |
| Early clickable walkthroughs with the client | Play | ✓ Seen: APL-R-001, APL-R-007 | – Not seen | ✓ Seen: JUR-R-005 | Emerging: seen in 2 of 3 projects |
| Testing joins refinement and shares the Definition of Done | Play | ✓ Seen: APL-R-005 | ✓ Seen: AVG-R-008 | – Not seen | Emerging: seen in 2 of 3 projects |
| Waiting on other teams for access, data or APIs | Trap | ✓ Seen: APL-R-009, APL-R-010, APL-R-011 | ✓ Seen: AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-024, AVG-R-026 | – Not seen | Emerging: seen in 2 of 3 projects |
| Saying yes to new scope without an estimate | Trap | – Not seen | ✓ Seen: AVG-R-013, AVG-R-022 | ✓ Seen: JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027 | Emerging: seen in 2 of 3 projects |
| Building on an unsettled technical foundation | Trap | – Not seen | ✓ Seen: AVG-R-004, AVG-R-026 | ✓ Seen: JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033 | Emerging: seen in 2 of 3 projects |
| Manual regression that does not fit the window | Trap | ✓ Seen: APL-R-014 | – Not seen | ✓ Seen: JUR-R-020, JUR-R-026 | Emerging: seen in 2 of 3 projects |
| One incident lead and a no-fault write-up | Play | ✓ Seen: APL-R-025, APL-R-026, APL-R-027 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Spread code review across the team | Play | ✓ Seen: APL-R-006, APL-R-008 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Agreed defect severity guide | Play | ✓ Seen: APL-R-015, APL-R-017, APL-R-020 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Client UAT testers pulled away by month-end work | Trap | ✓ Seen: APL-R-018, APL-R-019 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| One owner for every integration join | Play and trap | – Not seen | ✓ Seen: AVG-R-001, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-029, AVG-R-030, AVG-R-031 | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Pair front-end and back-end work | Play | – Not seen | ✓ Seen: AVG-R-007 | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Borrowed cut-over checklist | Play | – Not seen | ✓ Seen: AVG-R-028 | – Not seen | Single-project lesson: seen in 1 of 3 projects |
| Status stays green while problems grow | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035 | Single-project lesson: seen in 1 of 3 projects |
| Late changes going in on release day | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-030, JUR-R-031 | Single-project lesson: seen in 1 of 3 projects |
| Retro actions carried over with no follow-up | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-012, JUR-R-015, JUR-R-021 | Single-project lesson: seen in 1 of 3 projects |
| Builds reach testing the night before the demo | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-010, JUR-R-011, JUR-R-016, JUR-R-034 | Single-project lesson: seen in 1 of 3 projects |
| Sustained extra hours near release | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-028 | Single-project lesson: seen in 1 of 3 projects |

Text alternative:
- Quick, open updates to the client when things go wrong: play, seen in APL, AVG and JUR.
- Test environments and data that do not match production: trap, seen in APL, AVG and JUR.
- Requirements left as headlines: trap, seen in APL, AVG and JUR.
- Walk through real cases before writing stories: play, seen in APL and AVG.
- Impact note and client sign-off for every change: play, seen in APL and AVG.
- Prove the risky technical part in Design: play, seen in APL and AVG.
- Early clickable walkthroughs with the client: play, seen in APL and JUR.
- Testing joins refinement and shares the Definition of Done: play, seen in APL and AVG.
- Waiting on other teams for access, data or APIs: trap, seen in APL and AVG.
- Saying yes to new scope without an estimate: trap, seen in AVG and JUR.
- Building on an unsettled technical foundation: trap, seen in AVG and JUR.
- Manual regression that does not fit the window: trap, seen in APL and JUR.
- Single-project lessons: 12 in total (4 from APL, 3 from AVG, 5 from JUR). Each is seen in one project only.

## 3. Pattern cards

### Strong

### Quick, open updates to the client when things go wrong (Play)
- **What it is:** When something breaks or slips, the client hears what is happening, with numbers, before they have to chase.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 2 (Client, Delivery Manager/Architect).
- **Evidence:** APL: APL-R-022, APL-R-027. AVG: AVG-R-017. JUR: JUR-R-032.
- **In their words:** "We knew what was going on before we had to chase anyone." (APL-R-027); "Thanks for explaining so quickly, the side-by-side numbers helped a lot." (AVG-R-017); "the team never stopped picking up the phone" (JUR-R-032)
- **Differentiator check (plays only):** common practice, not a differentiator, because also seen in JUR-R-032 (JUR has the largest slip and budget variance).
- **Counter-evidence:** "Two weeks ago this was green. I need to understand how we got here this quickly." (JUR-R-023). Being reachable did not prevent a late surprise in JUR.
- **What a new PM can check in weeks 1 to 4:** Agree with the client how and how fast they hear about incidents. Check that bad-news updates include figures.

### Test environments and data that do not match production (Trap)
- **What it is:** Mocks, stale snapshots or mismatched environments hide problems that appear later in real conditions.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 4 (Dev, QA, Delivery Manager/Architect, Product & BA).
- **Evidence:** APL: APL-R-011, APL-R-024, APL-R-028. AVG: AVG-R-009, AVG-R-011, AVG-R-016, AVG-R-018. JUR: JUR-R-021.
- **In their words:** "the mocks were way too nice to us lol" (APL-R-011); "all our dry runs were on a snapshot thats 3 months old" (APL-R-024); "different runtime version between the two. again." (AVG-R-009); "slowness was the env not the app" (AVG-R-016)
- **Early signal (traps only):** first hint APL-R-011 (Build), damage showed APL-R-023 (Release, release paused and rolled back). Not early: first signal in Build. In AVG the first hint was AVG-R-009 (Build), damage AVG-R-015 (Build, escalated to Red).
- **Counter-evidence:** none found. Fixes seen: AVG-R-008, AVG-R-011, APL-R-028.
- **What a new PM can check in weeks 1 to 4:** Is staging refreshed from masked production data before any release that touches data? Are versions pinned so local, test and staging match? Does the client know which environment they are looking at?

### Requirements left as headlines (Trap)
- **What it is:** Stories or features go into build without written detail, because the detail was cut short or the feature seemed simple.
- **Label:** Strong, seen in 3 of 3 projects. Speaker groups: 3 (Product & BA, Dev, QA).
- **Evidence:** APL: APL-R-029, APL-R-030. AVG: AVG-R-005, AVG-R-006. JUR: JUR-R-002.
- **In their words:** "we've got headlines, not details" (JUR-R-002); "I knew what I meant, just didn't write it down" (AVG-R-006); "we never wrote ACs for the exports bc they were 'just a download'" (APL-R-030)
- **Early signal (traps only):** first hint JUR-R-002 (Discovery), damage showed JUR-R-025 (UAT, issues in work signed off in March). Early. In AVG the first hint was AVG-R-005 (Build). In APL the gap showed only at APL-R-029 (Hypercare), where all 3 escaped defects were in the exports (escaped defects 3, projects.csv row APL).
- **Counter-evidence:** none found. The link from JUR-R-002 to JUR-R-025 is an inference for the PM to judge.
- **What a new PM can check in weeks 1 to 4:** Was discovery time cut? Do small items such as exports and downloads have acceptance criteria?

### Emerging

### Walk through real cases before writing stories (Play)
- **What it is:** Before writing stories, go through real cases with the people who do the work, and write worked examples into the acceptance criteria.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 1 (Product & BA). One group only.
- **Evidence:** APL: APL-R-002. AVG: AVG-R-006.
- **In their words:** "went through 3 real refund cases start to finish before writing any stories" (APL-R-002); "adding worked examples to every AC from now on" (AVG-R-006)
- **Differentiator check (plays only):** passes. Not seen in JUR.
- **Counter-evidence:** none found. In AVG it came only after rework in Build (AVG-R-005). The other side is the trap *Requirements left as headlines*.
- **What a new PM can check in weeks 1 to 4:** Has the team walked through real cases end to end with users before the first stories? Does each acceptance criterion carry a worked example?

### Impact note and client sign-off for every change (Play)
- **What it is:** Every change request gets a short note on effort, date risk and what drops out, and the client signs it before it reaches the backlog.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 3 (Client, Product & BA, Delivery Manager/Architect).
- **Evidence:** APL: APL-R-012, APL-R-013. AVG: AVG-R-023.
- **In their words:** "every CR gets a short impact note (effort / date risk / what drops out)" (APL-R-013); "partial refunds go to phase 2 so we keep the date" (APL-R-012); "CR form introduced." (AVG-R-023)
- **Differentiator check (plays only):** passes. Not seen in JUR, where a change was logged "as in scope 'for now'. no CR raised yet" (JUR-R-019).
- **Counter-evidence:** In AVG the form came late, in Test, after unlogged changes (AVG-R-013, AVG-R-022). The other side is the trap *Saying yes to new scope without an estimate*.
- **What a new PM can check in weeks 1 to 4:** Is there a written change route with an impact note and a named client signer before the first demo?

### Prove the risky technical part in Design (Play)
- **What it is:** Before committing, run a short spike or agree a written interface contract for the riskiest technical part.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Delivery Manager/Architect, Dev).
- **Evidence:** APL: APL-R-003, APL-R-004. AVG: AVG-R-003.
- **In their words:** "spike was worth it" (APL-R-004); "rather find that out now than in sprint 6" (APL-R-004); "Contract-first for all integrations: agreed API spec before build." (AVG-R-003)
- **Differentiator check (plays only):** passes. In JUR the opposite was chosen (JUR-R-003, JUR-R-004).
- **Counter-evidence:** AVG-R-004 (built against a spec still marked DRAFT) and "Contract-first only works if everyone sticks to the contract." (AVG-R-026). The other side is the trap *Building on an unsettled technical foundation*.
- **What a new PM can check in weeks 1 to 4:** Name the riskiest technical part and ask whether it has been spiked or contracted. Check that specs are final, not DRAFT, before build.

### Early clickable walkthroughs with the client (Play)
- **What it is:** Show the client working screens early and often instead of long documents.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Client, Dev).
- **Evidence:** APL: APL-R-001, APL-R-007. JUR: JUR-R-005.
- **In their words:** "we'd rather see something we can click on by end of month than get another 40 page spec" (APL-R-001); "Today's walkthrough was the first time I could actually picture my team using this." (APL-R-007); "the client loved the demo" (JUR-R-005)
- **Differentiator check (plays only):** common practice, not a differentiator, because also seen in JUR-R-005.
- **Counter-evidence:** In JUR more scope was asked for right after the demo (JUR-R-006), and later demo builds were barely tested (JUR-R-016).
- **What a new PM can check in weeks 1 to 4:** Pair every demo with the change route, so new asks from a demo go through an impact note.

### Testing joins refinement and shares the Definition of Done (Play)
- **What it is:** Testers are in refinement from the start and agree with developers what done means.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 1 (QA). One group only.
- **Evidence:** APL: APL-R-005. AVG: AVG-R-008.
- **In their words:** "being in refinement from the start = we write test cases with the story instead of after it gets thrown over to us" (APL-R-005); "it's not done until it passes against the real stub, not a local mock" (AVG-R-008)
- **Differentiator check (plays only):** passes. Not seen in JUR.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Are test cases written with each story? Is the Definition of Done written and agreed by both sides?

### Waiting on other teams for access, data or APIs (Trap)
- **What it is:** Work depends on teams outside the project (client IT, partner business units) for credentials, APIs or test data, and the wait is absorbed instead of managed.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 5 (Client, Delivery Manager/Architect, Dev, Product & BA, QA).
- **Evidence:** APL: APL-R-009, APL-R-010, APL-R-011. AVG: AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-024, AVG-R-026.
- **In their words:** "3 owners still TBC which is... not great" (AVG-R-001); "they do set their own priorities" (AVG-R-002); "Billing API delivery slipped 2 sprints (their side)." (AVG-R-010); "Card network sandbox access still pending with client IT." (APL-R-009)
- **Early signal (traps only):** first hint AVG-R-001 (Discovery), damage showed AVG-R-027 (UAT, go-live moved). Early. In APL the first hint was APL-R-009 (Build), damage APL-R-011 (Build).
- **Counter-evidence:** none found. APL raised the wait at steering with an owner and target date (APL-R-009) and slipped 3 days (projects.csv row APL).
- **What a new PM can check in weeks 1 to 4:** List every outside dependency with an owner and a needed-by date, and put each on the risk log on day one.

### Saying yes to new scope without an estimate (Trap)
- **What it is:** New asks are accepted in meetings or by direct messages, without an estimate or a change record.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 4 (Client, Product & BA, Delivery Manager/Architect, Dev).
- **Evidence:** AVG: AVG-R-013, AVG-R-022. JUR: JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027.
- **In their words:** "Should be pretty similar I'd think." (JUR-R-006); "we said yes to supplier view in the room. nobody estimated it. like, at all" (JUR-R-009); "I stopped counting at 9 things we said yes to in meetings" (JUR-R-027); "each one's tiny. together they're a sprint" (AVG-R-022)
- **Early signal (traps only):** first hint JUR-R-006 (Build), damage showed JUR-R-022 (Test, go-live at risk). Not early: first signal in Build. In AVG the first hint was AVG-R-013 (Build), damage AVG-R-022 (Test). Context: JUR-R-001 (Discovery) fixed the date before scope was known; whether that is an earlier hint is for the PM to judge.
- **Counter-evidence:** none found. JUR logged 3 change requests (projects.csv row JUR), the lowest of the three, while JUR-R-027 counts at least 9.
- **What a new PM can check in weeks 1 to 4:** Compare the change log with what was agreed in the last steering and demo. Any gap is this trap starting.

### Building on an unsettled technical foundation (Trap)
- **What it is:** A foundation choice (data layer, interface spec) is deferred or left in draft while build goes ahead on top of it.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 2 (Delivery Manager/Architect, Dev).
- **Evidence:** AVG: AVG-R-004, AVG-R-026. JUR: JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033.
- **In their words:** "Group agreed to 'revisit after MVP'." (JUR-R-003); "This is the data layer conversation from January." (JUR-R-017); "'refactor later' cost way more than doing it right would have" (JUR-R-033); "we're building against it anyway. feels like borrowing trouble" (AVG-R-004)
- **Early signal (traps only):** first hint JUR-R-003 (Design), damage showed JUR-R-024 (Test, new features paused for 3 sprints). Early. In AVG the first hint was AVG-R-004 (Design), damage AVG-R-026 (UAT).
- **Counter-evidence:** none found. Including AVG-R-004 is a judgment call: it is about a draft spec, not a data layer.
- **What a new PM can check in weeks 1 to 4:** Ask which decisions were parked until after MVP and put each on the risk log with a date.

### Manual regression that does not fit the window (Trap)
- **What it is:** Regression is mostly manual, so each change or release needs more test time than the schedule allows.
- **Label:** Emerging, seen in 2 of 3 projects. Speaker groups: 1 (QA). One group only.
- **Evidence:** APL: APL-R-014. JUR: JUR-R-020, JUR-R-026.
- **In their words:** "manual bit still takes 2 full days, tight vs the release window" (APL-R-014); "regression is all manual and takes longer than the sprint does" (JUR-R-020); "never any budget for automation" (JUR-R-026)
- **Early signal (traps only):** first hint APL-R-014 (Test). In JUR the first hint was JUR-R-020 (Test), damage JUR-R-025 (UAT). Not early: first signal in Test.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** How long does a full regression take, and does it fit one sprint and the release window? Is automation in the budget?

## 4. Single-project lessons

Within one project, speakers are reported only as Internal team or Client.

### One incident lead and a no-fault write-up (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team, Client.
- **Evidence:** APL-R-025, APL-R-026, APL-R-027.
- **In their words:** "having one person running the bridge call and everyone else heads down made such a difference" (APL-R-025); "Focus on what the process let through, not who ran the script." (APL-R-026)
- **Differentiator check:** passes. **Counter-evidence:** none found.

### Spread code review across the team (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** APL-R-006, APL-R-008.
- **In their words:** "PRs sitting 2-3 days waiting for review" (APL-R-006); "no single bottleneck" (APL-R-008)
- **Differentiator check:** passes. **Counter-evidence:** none found. Whether it helped is unknown.

### Agreed defect severity guide (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team, Client.
- **Evidence:** APL-R-015, APL-R-017, APL-R-020.
- **In their words:** "if it touches money it's High, no debate" (APL-R-017); "The daily defect summary in the shared sheet really helps." (APL-R-020)
- **Differentiator check:** passes. **Counter-evidence:** none found.

### Client UAT testers pulled away by month-end work (Trap, APL)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Client, Internal team.
- **Evidence:** APL-R-018, APL-R-019.
- **In their words:** "two of our UAT testers have been pulled onto month-end close next week" (APL-R-018); "Go-live date unchanged." (APL-R-019)
- **Early signal:** first hint APL-R-018 (UAT), damage APL-R-019 (UAT, window extended 3 days). Not early.
- **Counter-evidence:** none found.

### One owner for every integration join (Play and trap, AVG)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** AVG-R-001, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-029, AVG-R-030, AVG-R-031.
- **In their words:** "it's nobody's actual job to check the bits fit together" (AVG-R-012); "ping-pong defects down from 14 to 3 in 2 wks" (AVG-R-021); "next time name an integration lead in week 1, even part time" (AVG-R-030)
- **Early signal:** first hint AVG-R-001 (Discovery), damage AVG-R-029 (Hypercare, 5 of 7 production defects at the billing join; escaped defects 7, projects.csv row AVG). Early.
- **Counter-evidence:** none found.

### Pair front-end and back-end work (Play, AVG)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** AVG-R-007.
- **In their words:** "pairing FE + BE this sprint roughly halved the rework" (AVG-R-007)
- **Differentiator check:** passes. **Counter-evidence:** none found. The size of the reduction is not measured in projects.csv (unknown).

### Borrowed cut-over checklist (Play, AVG)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** AVG-R-028.
- **In their words:** "the cutover checklist we borrowed from another team = gold" (AVG-R-028)
- **Differentiator check:** passes. **Counter-evidence:** AVG still had 7 escaped defects (projects.csv row AVG), 5 at the billing join (AVG-R-029).

### Status stays green while problems grow (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team, Client.
- **Evidence:** JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035.
- **In their words:** "if we only count stuff that's actually done we're ~3 sprints behind" (JUR-R-014); "A green status should mean someone checked. Ours meant nobody had asked." (JUR-R-035)
- **Early signal:** first hint JUR-R-008 (Build), damage JUR-R-023 (Test). Not early.
- **Counter-evidence:** none in JUR. Contrast: APL raised Amber with an owner and date (APL-R-009).

### Late changes going in on release day (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** JUR-R-030, JUR-R-031.
- **In their words:** "someone merged a 'tiny fix' 2 hrs before go-live" (JUR-R-030); "should never have gone in on release day" (JUR-R-031)
- **Early signal:** first signal JUR-R-030 (Release), which is also the damage. Not early.
- **Counter-evidence:** none found.

### Retro actions carried over with no follow-up (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** JUR-R-012, JUR-R-015, JUR-R-021.
- **In their words:** "is anyone tracking these actions?" (JUR-R-015); "same 3 actions on the board as last month" (JUR-R-021)
- **Early signal:** first hint JUR-R-015 (Build), damage JUR-R-021 (Test). Not early.
- **Counter-evidence:** none found. Contrast: APL set a review date on its own action (APL-R-008).

### Builds reach testing the night before the demo (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** JUR-R-010, JUR-R-011, JUR-R-016, JUR-R-034.
- **In their words:** "build landed at 7pm the night before sprint review" (JUR-R-010); "signs off the demo build 2 days before, or there's no demo" (JUR-R-034)
- **Early signal:** first hint JUR-R-010 (Build), damage JUR-R-016 (Build). Not early.
- **Counter-evidence:** JUR-R-011 gives a cause: the screens kept changing.

### Sustained extra hours near release (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 3 projects. Speakers: Internal team.
- **Evidence:** JUR-R-028.
- **In their words:** "third weekend in a row on this" (JUR-R-028); "silly mistakes are creeping in" (JUR-R-028)
- **Early signal:** first signal JUR-R-028 (Release). Not early.
- **Counter-evidence:** none found.

## 5. Conflicts between closure reports and records
| Closure report says | Records show | IDs |
|---|---|---|
| AVG report line 31: *Contract-first API specifications* went well. | Build started on a spec still marked DRAFT, and the identity team changed token expiry without telling anyone, which blocked UAT logins. | AVG-R-004, AVG-R-025, AVG-R-026 |
| AVG report line 11: delays *came mainly from dependencies on partner teams*. | Partner delays are supported, but records also show unlogged changes, scope creep, a vague story and a 3-day environment scare that the summary does not mention. | AVG-R-010, AVG-R-013, AVG-R-022, AVG-R-005, AVG-R-018 |
| JUR report lines 11 and 36: timelines affected by *evolving business requirements*. | Additions were accepted in meetings with no estimate, and a data layer was deferred by choice in Design. | JUR-R-003, JUR-R-009, JUR-R-024, JUR-R-027 |
| JUR report line 24: 3 change requests logged (also projects.csv row JUR). | A team member counted at least 9 things agreed in meetings. | JUR-R-027 |
| JUR report line 31: *Rapid early progress and strong initial client engagement*. | Counting only done work, the team was about 3 sprints behind in Build, and work signed off in March was failing in UAT. | JUR-R-014, JUR-R-025 |
| JUR report line 37: technical foundations *required additional investment mid-project*. | The data layer was proposed in Design and deferred; the team says it should have been done in January. | JUR-R-003, JUR-R-024 |
| JUR report: does not mention status reporting or the release-day incident. | Status stayed green while the team reported being behind; a late merge broke single sign-on on go-live day. | JUR-R-013, JUR-R-014, JUR-R-035, JUR-R-030 |

No conflicts found for the APL report: each went well and could be improved line has supporting records (APL-R-001, APL-R-007, APL-R-003, APL-R-025, APL-R-026, APL-R-024, APL-R-029, APL-R-030). No pattern rests on a closure report alone, so no claim carries the tag reported, not corroborated.

## 6. Review section (PM to complete)
**Inputs used:** projects.csv (3 rows), records.csv (98 records: APL 32, AVG 31, JUR 35), 3 closure reports (APL, AVG, JUR).

**Inputs missing or flawed:** (from check_inputs.py, 6 findings)
- BLANK projects row JUR: prod_defects_escaped
- DATE NOT YYYY-MM-DD APL-R-016: '13/06/2025' (reported as found)
- BLANK APL-R-016: record_type (tagged by text)
- BLANK AVG-R-031: record_type (tagged by text)
- BLANK JUR-R-035: date (phase is Hypercare)
- GAP AVG: no 'Client steering' records, so client voice in AVG comes only from email
- Privacy notes (not findings): Product & BA, QA and Delivery Manager/Architect are under 3 people in each project (projects.csv rows APL, AVG, JUR). Pooled across the 3 projects: Product & BA 6, Dev 11, QA 6, Delivery Manager/Architect 4, so pooled names are used only on multi-project cards.

**Quotes relied on:** APL-R-001, APL-R-002, APL-R-004, APL-R-005, APL-R-006, APL-R-007, APL-R-008, APL-R-009, APL-R-011, APL-R-012, APL-R-013, APL-R-014, APL-R-017, APL-R-018, APL-R-019, APL-R-020, APL-R-024, APL-R-025, APL-R-026, APL-R-027, APL-R-030, AVG-R-001, AVG-R-002, AVG-R-003, AVG-R-004, AVG-R-006, AVG-R-007, AVG-R-008, AVG-R-009, AVG-R-010, AVG-R-012, AVG-R-016, AVG-R-017, AVG-R-021, AVG-R-022, AVG-R-023, AVG-R-026, AVG-R-028, AVG-R-030, JUR-R-002, JUR-R-003, JUR-R-005, JUR-R-006, JUR-R-009, JUR-R-010, JUR-R-014, JUR-R-015, JUR-R-017, JUR-R-019, JUR-R-020, JUR-R-021, JUR-R-023, JUR-R-026, JUR-R-027, JUR-R-028, JUR-R-030, JUR-R-031, JUR-R-032, JUR-R-033, JUR-R-034, JUR-R-035.

**Context or unknown:**
- Escaped defects for JUR are unknown (blank).
- Records tagged but not placed in a pattern: APL-R-016 (defect fix, library default), APL-R-021 (client unsure of go-live date), APL-R-023 (release paused, damage record for the environment trap), APL-R-031 (thanks for support on release night), APL-R-032 (closure), AVG-R-014, AVG-R-015 (performance scare, part of the environment trap), AVG-R-025, AVG-R-027 (UAT logins, go-live moved), JUR-R-001 (fixed date), JUR-R-029 (go-live record).
- Links between a first hint and later damage are the drafter's reading of the records, not stated as cause in the data.
- No industry benchmark was used.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Quick, open updates to the client when things go wrong | Strong (3 of 3), common practice, not a differentiator | | |
| Test environments and data that do not match production | Strong (3 of 3) | | |
| Requirements left as headlines | Strong (3 of 3) | | |
| Walk through real cases before writing stories | Emerging (2 of 3) | | |
| Impact note and client sign-off for every change | Emerging (2 of 3) | | |
| Prove the risky technical part in Design | Emerging (2 of 3) | | |
| Early clickable walkthroughs with the client | Emerging (2 of 3), common practice, not a differentiator | | |
| Testing joins refinement and shares the Definition of Done | Emerging (2 of 3) | | |
| Waiting on other teams for access, data or APIs | Emerging (2 of 3) | | |
| Saying yes to new scope without an estimate | Emerging (2 of 3) | | |
| Building on an unsettled technical foundation | Emerging (2 of 3) | | |
| Manual regression that does not fit the window | Emerging (2 of 3) | | |
| One incident lead and a no-fault write-up | Single-project lesson (APL) | | |
| Spread code review across the team | Single-project lesson (APL) | | |
| Agreed defect severity guide | Single-project lesson (APL) | | |
| Client UAT testers pulled away by month-end work | Single-project lesson (APL) | | |
| One owner for every integration join | Single-project lesson (AVG) | | |
| Pair front-end and back-end work | Single-project lesson (AVG) | | |
| Borrowed cut-over checklist | Single-project lesson (AVG) | | |
| Status stays green while problems grow | Single-project lesson (JUR) | | |
| Late changes going in on release day | Single-project lesson (JUR) | | |
| Retro actions carried over with no follow-up | Single-project lesson (JUR) | | |
| Builds reach testing the night before the demo | Single-project lesson (JUR) | | |
| Sustained extra hours near release | Single-project lesson (JUR) | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
