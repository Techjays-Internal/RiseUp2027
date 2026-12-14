> SYNTHETIC DATA: illustration only, not evidence.

# Plays and traps: draft for PM review

Data used: projects.csv, records.csv, APL_apollo_13_closure_report.md, AVG_avengers_closure_report.md, JUR_jurassic_park_closure_report.md, TOY_toy_story_closure_report.md. Run date: 2026-12-17. Projects: 4. Records: 128.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

These patterns are hypotheses for a new PM to check, not proven rules. Both scripts were run with code execution; their exact output is saved in script_output.txt.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|
| APL | 3 | +26, +6.2% | 41 | 3 | 4.4 | projects.csv row APL |
| AVG | 28 | +58, +9.5% | 63 | 7 | 3.9 | projects.csv row AVG |
| JUR | 109 | +132, +34.7% | 118 | unknown (blank) | 2.8 | projects.csv row JUR |
| TOY | 42 | +21, +6.0% | 37 | 4 | unknown (blank) | projects.csv row TOY |

Change requests logged: APL 6 (projects.csv row APL), AVG 9 (projects.csv row AVG), JUR 3 (projects.csv row JUR), TOY 4 (projects.csv row TOY).

Largest go-live slip: JUR (109 days, projects.csv row JUR). Largest budget variance: JUR (+34.7%, projects.csv row JUR).

## 2. Evidence matrix
Symbols: ✓ seen, – not seen. Play = helped. Trap = hurt.
| Pattern | Type | APL | AVG | JUR | TOY | Label |
|---|---|---|---|---|---|---|
| Walk through real cases before writing stories | Play | ✓ Seen: APL-R-002 | ✓ Seen: AVG-R-006 | – Not seen | ✓ Seen: TOY-R-002 | Strong: seen in 3 of 4 projects |
| Impact note and sponsor sign-off for every change | Play | ✓ Seen: APL-R-012, APL-R-013 | ✓ Seen: AVG-R-023 | – Not seen | ✓ Seen: TOY-R-010 | Strong: seen in 3 of 4 projects |
| Quick, open updates to the client when things go wrong | Play | ✓ Seen: APL-R-022, APL-R-027 | ✓ Seen: AVG-R-017 | ✓ Seen: JUR-R-032 | – Not seen | Strong: seen in 3 of 4 projects |
| Prove the risky technical part in Design | Play | ✓ Seen: APL-R-003, APL-R-004 | ✓ Seen: AVG-R-003 | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Early clickable walkthroughs with the client | Play | ✓ Seen: APL-R-001, APL-R-007 | – Not seen | ✓ Seen: JUR-R-005 | – Not seen | Emerging: seen in 2 of 4 projects |
| Testing joins refinement and shares the Definition of Done | Play | ✓ Seen: APL-R-005 | ✓ Seen: AVG-R-008 | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Code freeze and release checklist before cut-over | Play | – Not seen | ✓ Seen: AVG-R-028 | – Not seen | ✓ Seen: TOY-R-012, TOY-R-017, TOY-R-024 | Emerging: seen in 2 of 4 projects |
| Waiting on other teams for access, data or APIs | Trap | ✓ Seen: APL-R-009, APL-R-010, APL-R-011 | ✓ Seen: AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-024, AVG-R-026 | – Not seen | ✓ Seen: TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-018, TOY-R-019, TOY-R-020 | Strong: seen in 3 of 4 projects |
| Test environments and data that do not match production | Trap | ✓ Seen: APL-R-011, APL-R-024, APL-R-028 | ✓ Seen: AVG-R-009, AVG-R-011, AVG-R-016, AVG-R-018 | ✓ Seen: JUR-R-021 | – Not seen | Strong: seen in 3 of 4 projects |
| Requirements left as headlines | Trap | ✓ Seen: APL-R-029, APL-R-030 | ✓ Seen: AVG-R-005, AVG-R-006 | ✓ Seen: JUR-R-002 | – Not seen | Strong: seen in 3 of 4 projects |
| Saying yes to new scope without an estimate | Trap | – Not seen | ✓ Seen: AVG-R-013, AVG-R-022 | ✓ Seen: JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027 | – Not seen | Emerging: seen in 2 of 4 projects |
| Status stays green while problems grow | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035 | ✓ Seen: TOY-R-008, TOY-R-019, TOY-R-020 | Emerging: seen in 2 of 4 projects |
| Building on an unsettled technical foundation | Trap | – Not seen | ✓ Seen: AVG-R-004, AVG-R-026 | ✓ Seen: JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033 | – Not seen | Emerging: seen in 2 of 4 projects |
| Manual regression that does not fit the window | Trap | ✓ Seen: APL-R-014 | – Not seen | ✓ Seen: JUR-R-020, JUR-R-026 | – Not seen | Emerging: seen in 2 of 4 projects |
| Late changes going into a tested build | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-030, JUR-R-031 | ✓ Seen: TOY-R-009 | Emerging: seen in 2 of 4 projects |
| Client UAT testers pulled away by period-end work | Trap | ✓ Seen: APL-R-018, APL-R-019 | – Not seen | – Not seen | ✓ Seen: TOY-R-021 | Emerging: seen in 2 of 4 projects |
| One incident lead and a no-fault write-up | Play | ✓ Seen: APL-R-025, APL-R-026, APL-R-027 | – Not seen | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Spread code review across the team | Play | ✓ Seen: APL-R-006, APL-R-008 | – Not seen | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Agreed defect severity guide | Play | ✓ Seen: APL-R-015, APL-R-017, APL-R-020 | – Not seen | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| One owner for every integration join | Play and trap | – Not seen | ✓ Seen: AVG-R-001, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-029, AVG-R-030, AVG-R-031 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Pair front-end and back-end work | Play | – Not seen | ✓ Seen: AVG-R-007 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Retro actions carried over with no follow-up | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-012, JUR-R-015, JUR-R-021 | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Builds reach testing the night before the demo | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-010, JUR-R-011, JUR-R-016, JUR-R-034 | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Sustained extra hours near release | Trap | – Not seen | – Not seen | ✓ Seen: JUR-R-028 | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Client champions in each region | Play | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-R-004, TOY-R-006, TOY-R-028 | Single-project lesson: seen in 1 of 4 projects |
| Region-by-region rollout with parallel runs | Play | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-R-003, TOY-R-013, TOY-R-025 | Single-project lesson: seen in 1 of 4 projects |
| Users hold on to the old ways | Trap | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027 | Single-project lesson: seen in 1 of 4 projects |
| Legacy data messier than estimated | Trap | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-R-011, TOY-R-014, TOY-R-023, TOY-R-029 | Single-project lesson: seen in 1 of 4 projects |

Text alternative:
- Walk through real cases before writing stories: play, seen in APL, AVG and TOY.
- Impact note and sponsor sign-off for every change: play, seen in APL, AVG and TOY.
- Quick, open updates to the client when things go wrong: play, seen in APL, AVG and JUR.
- Prove the risky technical part in Design: play, seen in APL and AVG.
- Early clickable walkthroughs with the client: play, seen in APL and JUR.
- Testing joins refinement and shares the Definition of Done: play, seen in APL and AVG.
- Code freeze and release checklist before cut-over: play, seen in AVG and TOY.
- Waiting on other teams for access, data or APIs: trap, seen in APL, AVG and TOY.
- Test environments and data that do not match production: trap, seen in APL, AVG and JUR.
- Requirements left as headlines: trap, seen in APL, AVG and JUR.
- Saying yes to new scope without an estimate: trap, seen in AVG and JUR.
- Status stays green while problems grow: trap, seen in JUR and TOY.
- Building on an unsettled technical foundation: trap, seen in AVG and JUR.
- Manual regression that does not fit the window: trap, seen in APL and JUR.
- Late changes going into a tested build: trap, seen in JUR and TOY.
- Client UAT testers pulled away by period-end work: trap, seen in APL and TOY.
- Single-project lessons: 12 in total (3 from APL, 2 from AVG, 3 from JUR, 4 from TOY). Each is seen in one project only.

## 3. Pattern cards

### Strong

### Walk through real cases before writing stories (Play)
- **What it is:** Before writing stories, go through real cases or real use with the people who do the work, and write worked examples into the acceptance criteria.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 1 (Product & BA). One group only.
- **Evidence:** APL: APL-R-002. AVG: AVG-R-006. TOY: TOY-R-002.
- **In their words:** "went through 3 real refund cases start to finish before writing any stories" (APL-R-002); "found 11 workarounds that aren't written down anywhere" (TOY-R-002); "adding worked examples to every AC from now on" (AVG-R-006)
- **Differentiator check (plays only):** passes. Not seen in JUR, the project with the largest slip and budget variance.
- **Counter-evidence:** none found. In AVG the habit came only after a rework problem in Build (AVG-R-005). The other side of this play is the trap *Requirements left as headlines*.
- **What a new PM can check in weeks 1 to 4:** Has the team walked through at least a few real cases end to end with users before the first stories were written? Does each acceptance criterion carry a worked example?

### Impact note and sponsor sign-off for every change (Play)
- **What it is:** Every change request gets a short note on effort, date risk and what drops out, and the client signs it before it reaches the backlog.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 3 (Client, Product & BA, Delivery Manager/Architect).
- **Evidence:** APL: APL-R-012, APL-R-013. AVG: AVG-R-023. TOY: TOY-R-010.
- **In their words:** "every CR gets a short impact note (effort / date risk / what drops out)" (APL-R-013); "partial refunds go to phase 2 so we keep the date" (APL-R-012); "client signed off with the impact noted" (TOY-R-010)
- **Differentiator check (plays only):** passes. Not seen in JUR, where a change was logged "as in scope 'for now'. no CR raised yet" (JUR-R-019).
- **Counter-evidence:** In AVG the form came late ("Anything new after 1 Sep goes through impact assessment first." (AVG-R-023)), after changes had already gone in unlogged (AVG-R-013, AVG-R-022). The other side of this play is the trap *Saying yes to new scope without an estimate*.
- **What a new PM can check in weeks 1 to 4:** Is there a written change route with an impact note and a named client signer, agreed before the first demo? Are any requests reaching developers directly?

### Quick, open updates to the client when things go wrong (Play)
- **What it is:** When something breaks or slips, the client hears what is happening, with numbers, before they have to chase.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 2 (Client, Delivery Manager/Architect).
- **Evidence:** APL: APL-R-022, APL-R-027. AVG: AVG-R-017. JUR: JUR-R-032.
- **In their words:** "We knew what was going on before we had to chase anyone." (APL-R-027); "Thanks for explaining so quickly, the side-by-side numbers helped a lot." (AVG-R-017); "the team never stopped picking up the phone" (JUR-R-032)
- **Differentiator check (plays only):** common practice, not a differentiator, because also seen in JUR-R-032 (JUR has the largest slip and budget variance).
- **Counter-evidence:** "Two weeks ago this was green. I need to understand how we got here this quickly." (JUR-R-023) Being reachable did not stop a late surprise in JUR.
- **What a new PM can check in weeks 1 to 4:** Agree with the client how and how fast they will hear about incidents. Check that the first bad-news update includes figures, not only reassurance.

### Waiting on other teams for access, data or APIs (Trap)
- **What it is:** Work depends on teams outside the project (client IT, partner business units, legacy system owners) for credentials, APIs or test data, and the wait is absorbed instead of managed.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 5 (Client, Delivery Manager/Architect, Dev, Product & BA, QA).
- **Evidence:** APL: APL-R-009, APL-R-010, APL-R-011. AVG: AVG-R-001, AVG-R-002, AVG-R-010, AVG-R-024, AVG-R-026. TOY: TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-018, TOY-R-019, TOY-R-020.
- **In their words:** "3 owners still TBC which is... not great" (AVG-R-001); "Billing API delivery slipped 2 sprints (their side)." (AVG-R-010); "UAT start delayed 3 wks waiting on test data. This was not on the risk log." (TOY-R-019); "we mentioned the extract delays every single sprint. just never called it a risk" (TOY-R-020)
- **Early signal (traps only):** first hint AVG-R-001 (Discovery), damage showed AVG-R-027 (UAT, go-live moved). Early. In TOY the first hint was TOY-R-005 (Build), damage TOY-R-019 (UAT). In APL the first hint was APL-R-009 (Build), damage APL-R-011 (Build).
- **Counter-evidence:** none found. APL shows a milder outcome: the wait was raised at steering with an owner and target date (APL-R-009), and APL slipped 3 days (projects.csv row APL).
- **What a new PM can check in weeks 1 to 4:** List every outside dependency with an owner and a needed-by date. Put each on the risk log on day one, even if it looks small.

### Test environments and data that do not match production (Trap)
- **What it is:** Mocks, stale snapshots or mismatched environments hide problems that appear later in real conditions.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 4 (Dev, QA, Delivery Manager/Architect, Product & BA).
- **Evidence:** APL: APL-R-011, APL-R-024, APL-R-028. AVG: AVG-R-009, AVG-R-011, AVG-R-016, AVG-R-018. JUR: JUR-R-021.
- **In their words:** "the mocks were way too nice to us lol" (APL-R-011); "all our dry runs were on a snapshot thats 3 months old" (APL-R-024); "different runtime version between the two. again." (AVG-R-009); "slowness was the env not the app" (AVG-R-016)
- **Early signal (traps only):** first hint APL-R-011 (Build), damage showed APL-R-023 (Release, release paused and rolled back). Not early: first signal in Build. In AVG the first hint was AVG-R-009 (Build), damage AVG-R-015 (Build, escalated to Red).
- **Counter-evidence:** none found. Fixes seen: AVG-R-008, AVG-R-011, APL-R-028.
- **What a new PM can check in weeks 1 to 4:** Is staging refreshed from masked production data before any release that touches data? Are versions pinned so local, test and staging match? Does the client know which environment they are looking at?

### Requirements left as headlines (Trap)
- **What it is:** Stories or features go into build without written detail, because the detail was cut short or the feature seemed simple.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: 3 (Product & BA, Dev, QA).
- **Evidence:** APL: APL-R-029, APL-R-030. AVG: AVG-R-005, AVG-R-006. JUR: JUR-R-002.
- **In their words:** "we've got headlines, not details" (JUR-R-002); "I knew what I meant, just didn't write it down" (AVG-R-006); "we never wrote ACs for the exports bc they were 'just a download'" (APL-R-030)
- **Early signal (traps only):** first hint JUR-R-002 (Discovery), damage showed JUR-R-025 (UAT, issues in work signed off in March). Early. In AVG the first hint was AVG-R-005 (Build), with rework in Build. In APL the gap showed only at APL-R-029 (Hypercare), where all 3 escaped defects were in the exports (escaped defects 3, projects.csv row APL).
- **Counter-evidence:** none found. The link from JUR-R-002 to JUR-R-025 is an inference; the PM should judge it.
- **What a new PM can check in weeks 1 to 4:** Was discovery time cut? Do small items such as exports and downloads have acceptance criteria?

### Emerging

### Prove the risky technical part in Design (Play)
- **What it is:** Before committing, run a short spike or agree a written interface contract for the riskiest technical part.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 2 (Delivery Manager/Architect, Dev).
- **Evidence:** APL: APL-R-003, APL-R-004. AVG: AVG-R-003.
- **In their words:** "spike was worth it" (APL-R-004); "rather find that out now than in sprint 6" (APL-R-004); "Contract-first for all integrations: agreed API spec before build." (AVG-R-003)
- **Differentiator check (plays only):** passes. In JUR the opposite was chosen (JUR-R-003, JUR-R-004).
- **Counter-evidence:** AVG-R-004 (team built against a spec still marked DRAFT) and "Contract-first only works if everyone sticks to the contract." (AVG-R-026) The other side is the trap *Building on an unsettled technical foundation*.
- **What a new PM can check in weeks 1 to 4:** Name the single riskiest technical part and ask whether it has been spiked or contracted. Check that agreed specs are final, not DRAFT, before build starts.

### Early clickable walkthroughs with the client (Play)
- **What it is:** Show the client working screens early and often instead of long documents.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 2 (Client, Dev).
- **Evidence:** APL: APL-R-001, APL-R-007. JUR: JUR-R-005.
- **In their words:** "we'd rather see something we can click on by end of month than get another 40 page spec" (APL-R-001); "Today's walkthrough was the first time I could actually picture my team using this." (APL-R-007); "the client loved the demo" (JUR-R-005)
- **Differentiator check (plays only):** common practice, not a differentiator, because also seen in JUR-R-005 (JUR has the largest slip and budget variance).
- **Counter-evidence:** In JUR the next steering asked for more scope right after the demo (JUR-R-006), and later demo builds were barely tested (JUR-R-016). Demos alone did not protect JUR.
- **What a new PM can check in weeks 1 to 4:** Pair every demo with the change route: new asks raised in a demo go through the impact note, not straight into the plan.

### Testing joins refinement and shares the Definition of Done (Play)
- **What it is:** Testers are in refinement from the start and agree with developers what done means.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 1 (QA). One group only.
- **Evidence:** APL: APL-R-005. AVG: AVG-R-008.
- **In their words:** "being in refinement from the start = we write test cases with the story instead of after it gets thrown over to us" (APL-R-005); "it's not done until it passes against the real stub, not a local mock" (AVG-R-008)
- **Differentiator check (plays only):** passes. Not seen in JUR.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Are test cases written with each story? Is the Definition of Done written down and agreed by both sides?

### Code freeze and release checklist before cut-over (Play)
- **What it is:** Stop changes a few days before each cut-over, use a written release checklist and rehearse rollback.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 3 (Delivery Manager/Architect, QA, Dev).
- **Evidence:** AVG: AVG-R-028. TOY: TOY-R-012, TOY-R-017, TOY-R-024.
- **In their words:** "Code freeze 3 working days before every cut-over." (TOY-R-012); "we actually tested what shipped for once" (TOY-R-017); "the cutover checklist we borrowed from another team = gold" (AVG-R-028); "Rollback rehearsed twice before region 3 cutover." (TOY-R-024)
- **Differentiator check (plays only):** passes. Not seen in JUR, which had no code freeze (JUR-R-030).
- **Counter-evidence:** none found. In TOY the freeze came after a late merge (TOY-R-009). The other side is the trap *Late changes going into a tested build*.
- **What a new PM can check in weeks 1 to 4:** Is the freeze window and release checklist in the plan now, not first written in the release month?

### Saying yes to new scope without an estimate (Trap)
- **What it is:** New asks are accepted in meetings or by direct messages, without an estimate or a change record.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 4 (Client, Product & BA, Delivery Manager/Architect, Dev).
- **Evidence:** AVG: AVG-R-013, AVG-R-022. JUR: JUR-R-006, JUR-R-007, JUR-R-008, JUR-R-009, JUR-R-018, JUR-R-019, JUR-R-027.
- **In their words:** "Should be pretty similar I'd think." (JUR-R-006); "we said yes to supplier view in the room. nobody estimated it. like, at all" (JUR-R-009); "the log says 3 CRs. I stopped counting at 9 things we said yes to in meetings" (JUR-R-027); "each one's tiny. together they're a sprint" (AVG-R-022)
- **Early signal (traps only):** first hint JUR-R-006 (Build), damage showed JUR-R-022 (Test, go-live at risk). Not early: first signal in Build. In AVG the first hint was AVG-R-013 (Build), damage AVG-R-022 (Test). Context: JUR-R-001 (Discovery) set a fixed date before scope was known; whether that counts as an earlier hint is for the PM to judge.
- **Counter-evidence:** none found. JUR logged 3 change requests (projects.csv row JUR), the lowest of the four, while JUR-R-027 says at least 9 were agreed.
- **What a new PM can check in weeks 1 to 4:** Compare the change log with what was agreed in the last steering and demo notes. Any gap is this trap starting.

### Status stays green while problems grow (Trap)
- **What it is:** Status reports stay green while the team's own records describe slippage or unlogged risks.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 4 (Delivery Manager/Architect, Dev, Client, QA).
- **Evidence:** JUR: JUR-R-008, JUR-R-013, JUR-R-014, JUR-R-022, JUR-R-023, JUR-R-035. TOY: TOY-R-008, TOY-R-019, TOY-R-020.
- **In their words:** "if we only count stuff that's actually done we're ~3 sprints behind" (JUR-R-014); "A green status should mean someone checked. Ours meant nobody had asked." (JUR-R-035); "Green. Sprint goals met. No new risks." (TOY-R-008); "This was not on the risk log." (TOY-R-019)
- **Early signal (traps only):** first hint JUR-R-008 (Build), damage showed JUR-R-023 (Test). Not early: first signal in Build. In TOY the first hint was TOY-R-008 (Build), damage TOY-R-019 (UAT).
- **Counter-evidence:** none contradicts it. Contrast: APL raised Amber with an owner and target date (APL-R-009).
- **What a new PM can check in weeks 1 to 4:** Before sending a status, compare it with the last retro and triage notes. Count only work that is actually done.

### Building on an unsettled technical foundation (Trap)
- **What it is:** A foundation choice (data layer, interface spec) is deferred or left in draft while build goes ahead on top of it.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 2 (Delivery Manager/Architect, Dev).
- **Evidence:** AVG: AVG-R-004, AVG-R-026. JUR: JUR-R-003, JUR-R-004, JUR-R-017, JUR-R-024, JUR-R-033.
- **In their words:** "Group agreed to 'revisit after MVP'." (JUR-R-003); "This is the data layer conversation from January." (JUR-R-017); "'refactor later' cost way more than doing it right would have" (JUR-R-033); "we're building against it anyway. feels like borrowing trouble" (AVG-R-004)
- **Early signal (traps only):** first hint JUR-R-003 (Design), damage showed JUR-R-024 (Test, new features paused for 3 sprints). Early. In AVG the first hint was AVG-R-004 (Design), damage AVG-R-026 (UAT).
- **Counter-evidence:** none found. Including AVG-R-004 here is a judgment call: it is about a draft spec, not a data layer.
- **What a new PM can check in weeks 1 to 4:** Ask the team which decisions were parked until after MVP and put each on the risk log with a date.

### Manual regression that does not fit the window (Trap)
- **What it is:** Regression is mostly manual, so each change or release needs more test time than the schedule allows.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 1 (QA). One group only.
- **Evidence:** APL: APL-R-014. JUR: JUR-R-020, JUR-R-026.
- **In their words:** "manual bit still takes 2 full days, tight vs the release window" (APL-R-014); "regression is all manual and takes longer than the sprint does" (JUR-R-020); "never any budget for automation" (JUR-R-026)
- **Early signal (traps only):** first hint APL-R-014 (Test). In JUR the first hint was JUR-R-020 (Test), damage JUR-R-025 (UAT). Not early: first signal in Test.
- **Counter-evidence:** none found. APL had about 70% automated (APL-R-014) and the smallest slip (3 days, projects.csv row APL).
- **What a new PM can check in weeks 1 to 4:** How long does a full regression take today, and does it fit inside one sprint and the release window? Is automation in the budget?

### Late changes going into a tested build (Trap)
- **What it is:** Code is merged after testing has signed off, so what ships is not what was tested.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 2 (QA, Dev).
- **Evidence:** JUR: JUR-R-030, JUR-R-031. TOY: TOY-R-009.
- **In their words:** "a merge went in after we'd signed off the build" (TOY-R-009); "someone merged a 'tiny fix' 2 hrs before go-live" (JUR-R-030); "should never have gone in on release day" (JUR-R-031)
- **Early signal (traps only):** first hint TOY-R-009 (Build); TOY then added a code freeze (TOY-R-012). In JUR the first signal JUR-R-030 (Release) was also the damage. Not early: first signal in Build.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** Is there a rule for who can merge after sign-off? See the play *Code freeze and release checklist before cut-over*.

### Client UAT testers pulled away by period-end work (Trap)
- **What it is:** The UAT window lands on the client's month-end or year-end, and client testers lose time.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: 2 (Client, Delivery Manager/Architect).
- **Evidence:** APL: APL-R-018, APL-R-019. TOY: TOY-R-021.
- **In their words:** "two of our UAT testers have been pulled onto month-end close next week" (APL-R-018); "our UAT testers are stretched with year-end so we've only got half days from them until mid-Dec" (TOY-R-021)
- **Early signal (traps only):** first hint APL-R-018 (UAT), damage showed APL-R-019 (UAT, window extended 3 days). Not early: first signal in UAT. In TOY the first hint was TOY-R-021 (UAT), alongside a UAT start already delayed (TOY-R-019).
- **Counter-evidence:** none found. APL absorbed it: "Go-live date unchanged." (APL-R-019)
- **What a new PM can check in weeks 1 to 4:** Put the client's financial calendar next to the planned UAT dates and ask for named testers with confirmed days.

## 4. Single-project lessons

Within one project, speakers are reported only as Internal team or Client.

### One incident lead and a no-fault write-up (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team, Client.
- **Evidence:** APL-R-025, APL-R-026, APL-R-027.
- **In their words:** "having one person running the bridge call and everyone else heads down made such a difference" (APL-R-025); "Focus on what the process let through, not who ran the script." (APL-R-026)
- **Differentiator check:** passes (not seen in JUR).
- **Counter-evidence:** none found.
- **Check:** Is there a named incident lead role and a write-up template before the first release?

### Spread code review across the team (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** APL-R-006, APL-R-008.
- **In their words:** "PRs sitting 2-3 days waiting for review" (APL-R-006); "no single bottleneck" (APL-R-008)
- **Differentiator check:** passes. **Counter-evidence:** none found. Whether the rota helped is not recorded (unknown).
- **Check:** How long do pull requests wait for review today?

### Agreed defect severity guide (Play, APL)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team, Client.
- **Evidence:** APL-R-015, APL-R-017, APL-R-020.
- **In their words:** "if it touches money it's High, no debate" (APL-R-017); "The daily defect summary in the shared sheet really helps." (APL-R-020)
- **Differentiator check:** passes. **Counter-evidence:** none found.
- **Check:** Is there a written severity guide before triage starts?

### One owner for every integration join (Play and trap, AVG)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** AVG-R-001, AVG-R-012, AVG-R-019, AVG-R-020, AVG-R-021, AVG-R-029, AVG-R-030, AVG-R-031.
- **In their words:** "it's nobody's actual job to check the bits fit together" (AVG-R-012); "ping-pong defects down from 14 to 3 in 2 wks" (AVG-R-021); "next time name an integration lead in week 1, even part time" (AVG-R-030)
- **Early signal:** first hint AVG-R-001 (Discovery), damage showed AVG-R-029 (Hypercare, 5 of 7 production defects at the billing join; escaped defects 7, projects.csv row AVG). Early.
- **Counter-evidence:** none found.
- **Check:** Is one person named to own the joins between systems in week 1?

### Pair front-end and back-end work (Play, AVG)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** AVG-R-007.
- **In their words:** "pairing FE + BE this sprint roughly halved the rework" (AVG-R-007)
- **Differentiator check:** passes. **Counter-evidence:** none found. The size of the reduction is not measured in projects.csv (unknown).

### Retro actions carried over with no follow-up (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** JUR-R-012, JUR-R-015, JUR-R-021.
- **In their words:** "is anyone tracking these actions?" (JUR-R-015); "same 3 actions on the board as last month" (JUR-R-021)
- **Early signal:** first hint JUR-R-015 (Build), damage showed JUR-R-021 (Test). Not early: first signal in Build.
- **Counter-evidence:** none found. Contrast: APL set a review date on its own action (APL-R-008).

### Builds reach testing the night before the demo (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** JUR-R-010, JUR-R-011, JUR-R-016, JUR-R-034.
- **In their words:** "build landed at 7pm the night before sprint review" (JUR-R-010); "the supplier screens changed twice this sprint" (JUR-R-011); "signs off the demo build 2 days before, or there's no demo" (JUR-R-034)
- **Early signal:** first hint JUR-R-010 (Build), damage showed JUR-R-016 (Build). Not early: first signal in Build.
- **Counter-evidence:** JUR-R-011 gives a cause (screens kept changing), linked to the scope trap.

### Sustained extra hours near release (Trap, JUR)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** JUR-R-028.
- **In their words:** "third weekend in a row on this" (JUR-R-028); "silly mistakes are creeping in" (JUR-R-028)
- **Early signal:** first signal JUR-R-028 (Release). Not early. The release-day incident followed (JUR-R-030); a causal link is context, not shown.
- **Counter-evidence:** none found.

### Client champions in each region (Play, TOY)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Client, Internal team.
- **Evidence:** TOY-R-004, TOY-R-006, TOY-R-028.
- **In their words:** "We'll put forward one champion per region to test early and bring their colleagues along." (TOY-R-004); "champions kept hypercare quiet" (TOY-R-028)
- **Differentiator check:** passes. **Counter-evidence:** none found.

### Region-by-region rollout with parallel runs (Play, TOY)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team, Client.
- **Evidence:** TOY-R-003, TOY-R-013, TOY-R-025.
- **In their words:** "Slower, but we can step back if a region struggles." (TOY-R-003); "Pilot region feedback's better than we expected tbh." (TOY-R-013)
- **Differentiator check:** passes. **Counter-evidence:** none found. TOY still slipped 42 days (projects.csv row TOY), for test data reasons (TOY-R-019).

### Users hold on to the old ways (Trap, TOY)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Client, Internal team.
- **Evidence:** TOY-R-001, TOY-R-015, TOY-R-016, TOY-R-026, TOY-R-027.
- **In their words:** "They won't give those up without a fight." (TOY-R-001); "half the worry was about training time, not the system" (TOY-R-016); "one training session per region wasn't enough" (TOY-R-027)
- **Early signal:** first hint TOY-R-001 (Discovery), damage showed TOY-R-026 (Hypercare, people keeping their own spreadsheets). Early.
- **Counter-evidence:** TOY-R-013 (even sceptics admit search is quicker).

### Legacy data messier than estimated (Trap, TOY)
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speakers: Internal team.
- **Evidence:** TOY-R-011, TOY-R-014, TOY-R-023, TOY-R-029.
- **In their words:** "data mapping took 2x the estimate" (TOY-R-014); "4 in prod, all edge cases in historical data pre-2012" (TOY-R-029)
- **Early signal:** first hint TOY-R-011 (Build), damage showed TOY-R-029 (Hypercare; escaped defects 4, projects.csv row TOY). Not early: first signal in Build.
- **Counter-evidence:** none found.

## 5. Conflicts between closure reports and records
| Closure report says | Records show | IDs |
|---|---|---|
| AVG report line 31: *Contract-first API specifications* went well. | Build started on a spec still marked DRAFT, and the identity team changed token expiry without telling anyone, which blocked UAT logins. | AVG-R-004, AVG-R-025, AVG-R-026 |
| AVG report line 11: delays *came mainly from dependencies on partner teams*. | Partner delays are supported, but records also show unlogged changes, scope creep, a vague story and a 3-day environment scare that the summary does not mention. | AVG-R-010, AVG-R-013, AVG-R-022, AVG-R-005, AVG-R-018 |
| JUR report lines 11 and 36: timelines affected by *evolving business requirements*. | Records show additions accepted in meetings with no estimate, and a data layer deferred by choice in Design. | JUR-R-003, JUR-R-009, JUR-R-024, JUR-R-027 |
| JUR report line 24: 3 change requests logged (also projects.csv row JUR). | A team member counted at least 9 things agreed in meetings. | JUR-R-027 |
| JUR report line 31: *Rapid early progress and strong initial client engagement*. | Counting only done work, the team was about 3 sprints behind in Build, and work signed off in March was failing in UAT. | JUR-R-014, JUR-R-025 |
| JUR report line 37: technical foundations *required additional investment mid-project*. | The data layer was proposed in Design and deferred; the team says it should have been done in January. | JUR-R-003, JUR-R-024 |
| JUR report: does not mention status reporting or the release-day incident. | Status stayed green while the team reported being behind; a late merge broke single sign-on on go-live day. | JUR-R-013, JUR-R-014, JUR-R-035, JUR-R-030 |
| TOY report line 11: *The delay came from a late start to UAT.* | Supported, but records show the extract delays were raised every sprint from Build and never logged as a risk; the report does not mention this. | TOY-R-005, TOY-R-007, TOY-R-019, TOY-R-020 |
| TOY report: does not mention user resistance. | Resistance was flagged by the client in Discovery and again in Test. | TOY-R-001, TOY-R-015 |

No conflicts found for the APL report: each went well and could be improved line has supporting records (APL-R-001, APL-R-007, APL-R-003, APL-R-025, APL-R-026, APL-R-024, APL-R-029, APL-R-030). No pattern rests on a closure report alone, so no claim carries the tag reported, not corroborated.

## 6. Review section (PM to complete)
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

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Walk through real cases before writing stories | Strong (3 of 4) | | |
| Impact note and sponsor sign-off for every change | Strong (3 of 4) | | |
| Quick, open updates to the client when things go wrong | Strong (3 of 4), common practice, not a differentiator | | |
| Waiting on other teams for access, data or APIs | Strong (3 of 4) | | |
| Test environments and data that do not match production | Strong (3 of 4) | | |
| Requirements left as headlines | Strong (3 of 4) | | |
| Prove the risky technical part in Design | Emerging (2 of 4) | | |
| Early clickable walkthroughs with the client | Emerging (2 of 4), common practice, not a differentiator | | |
| Testing joins refinement and shares the Definition of Done | Emerging (2 of 4) | | |
| Code freeze and release checklist before cut-over | Emerging (2 of 4) | | |
| Saying yes to new scope without an estimate | Emerging (2 of 4) | | |
| Status stays green while problems grow | Emerging (2 of 4) | | |
| Building on an unsettled technical foundation | Emerging (2 of 4) | | |
| Manual regression that does not fit the window | Emerging (2 of 4) | | |
| Late changes going into a tested build | Emerging (2 of 4) | | |
| Client UAT testers pulled away by period-end work | Emerging (2 of 4) | | |
| One incident lead and a no-fault write-up | Single-project lesson (APL) | | |
| Spread code review across the team | Single-project lesson (APL) | | |
| Agreed defect severity guide | Single-project lesson (APL) | | |
| One owner for every integration join | Single-project lesson (AVG) | | |
| Pair front-end and back-end work | Single-project lesson (AVG) | | |
| Retro actions carried over with no follow-up | Single-project lesson (JUR) | | |
| Builds reach testing the night before the demo | Single-project lesson (JUR) | | |
| Sustained extra hours near release | Single-project lesson (JUR) | | |
| Client champions in each region | Single-project lesson (TOY) | | |
| Region-by-region rollout with parallel runs | Single-project lesson (TOY) | | |
| Users hold on to the old ways | Single-project lesson (TOY) | | |
| Legacy data messier than estimated | Single-project lesson (TOY) | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
