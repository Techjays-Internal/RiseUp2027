Based on the 4 closure reports (APL, AVG, JUR, TOY). Blank figures: JUR escaped defects, TOY CSAT.
Found 4 Strong, 9 Emerging and 6 Single-project lessons.
Your checklists are attached (first two weeks, and all lessons by phase): download them and open them in Google Docs. Open **Why** for the evidence.

---

# Plays and traps: draft for PM review

Data used: APL_apollo_13_closure_report.md, AVG_avengers_closure_report.md, JUR_jurassic_park_closure_report.md, TOY_toy_story_closure_report.md. Run date: 2026-12-18. Projects: 4. Records: 0 (reports-only mode; 48 report items plus 4 summaries).
Mode: **Reports-only mode.** Every lesson below is **reported, not corroborated**: it comes from the closure reports alone, with no supporting discussion records.
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

These are hypotheses for a new PM to check on their own project, not proven rules.

## 1. Project baselines
Figures from each report's Key figures table. Slip = actual minus planned go-live date. Budget variance = actual minus planned budget (thousands), percent of planned, to 0.1%.

| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|---|
| APL | 3 | +26, +6.2% | 6 | 41 | 3 | 4.4 | APL-CR-KF |
| AVG | 28 | +58, +9.5% | 9 | 63 | 7 | 3.9 | AVG-CR-KF |
| JUR | 109 | +132, +34.7% | 3 | 118 | unknown (blank: not recorded) | 2.8 | JUR-CR-KF |
| TOY | 42 | +21, +6.0% | 4 | 37 | 4 | unknown (blank: not recorded) | TOY-CR-KF |

Largest go-live slip: JUR (109 days, JUR-CR-KF). Largest budget variance: JUR (+34.7%, JUR-CR-KF).
All 4 projects have both figures, so the differentiator check was run. The blanks (JUR escaped defects, TOY CSAT) are not used by the check, so no flag is provisional.
Note: JUR's change request count (3) may understate changes: "The change log records 3 change requests, though the team counted more additions agreed in meetings." (JUR-CR-I3)

## 2. Evidence matrix
Symbols: ✓ seen, – not seen. IDs ending -CR-W are the winning play side, -CR-I the early failure trap side.

| Pattern | Type | APL | AVG | JUR | TOY | Label |
|---|---|---|---|---|---|---|
| Learn the real work before writing stories | Winning play and early failure trap | ✓ Seen: APL-CR-W1 | – Not seen | ✓ Seen: JUR-CR-I1, JUR-CR-S | ✓ Seen: TOY-CR-W1 | Strong: seen in 3 of 4 projects |
| Impact note and signed approval for every scope change | Winning play and early failure trap | ✓ Seen: APL-CR-W4, APL-CR-S | ✓ Seen: AVG-CR-I4 | ✓ Seen: JUR-CR-I3 | ✓ Seen: TOY-CR-W3 | Strong: seen in 4 of 4 projects |
| Code freeze and cut-over checklist before each release | Winning play and early failure trap | – Not seen | ✓ Seen: AVG-CR-W6 | ✓ Seen: JUR-CR-I7 | ✓ Seen: TOY-CR-W4, TOY-CR-I1 | Strong: seen in 3 of 4 projects |
| Testing joins each story from refinement | Winning play and early failure trap | ✓ Seen: APL-CR-W3 | ✓ Seen: AVG-CR-W3 | ✓ Seen: JUR-CR-I5 | – Not seen | Strong: seen in 3 of 4 projects |
| Acceptance criteria with worked examples for every story | Early failure trap | ✓ Seen: APL-CR-I6 | ✓ Seen: AVG-CR-I3 | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Agree integration contracts and owners early | Winning play and early failure trap | ✓ Seen: APL-CR-I2 | ✓ Seen: AVG-CR-W1, AVG-CR-I1, AVG-CR-I2, AVG-CR-I7, AVG-CR-S | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Test environments that match production | Winning play and early failure trap | ✓ Seen: APL-CR-I5 | ✓ Seen: AVG-CR-W4, AVG-CR-I5 | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Load UAT test data before UAT starts | Early failure trap | – Not seen | ✓ Seen: AVG-CR-I6 | – Not seen | ✓ Seen: TOY-CR-I4, TOY-CR-S | Emerging: seen in 2 of 4 projects |
| Book client tester time around business calendar peaks | Early failure trap | ✓ Seen: APL-CR-I3 | – Not seen | – Not seen | ✓ Seen: TOY-CR-I5 | Emerging: seen in 2 of 4 projects |
| Shared defect severity guide and joint triage | Winning play | ✓ Seen: APL-CR-W6 | ✓ Seen: AVG-CR-W5 | – Not seen | – Not seen | Emerging: seen in 2 of 4 projects |
| Rehearse rollback and run release incidents from one bridge call | Winning play | ✓ Seen: APL-CR-W7 | – Not seen | – Not seen | ✓ Seen: TOY-CR-W5 | Emerging: seen in 2 of 4 projects |
| Prove the technical approach before committing | Winning play and early failure trap | ✓ Seen: APL-CR-W2 | – Not seen | ✓ Seen: JUR-CR-I2, JUR-CR-W2 | – Not seen | Emerging: seen in 2 of 4 projects |
| Raise risks and slippage early, with an owner and a date | Winning play and early failure trap | ✓ Seen: APL-CR-W5 | – Not seen | ✓ Seen: JUR-CR-I4 | – Not seen | Emerging: seen in 2 of 4 projects |
| Regional champions and enough user training | Winning play and early failure trap | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-CR-W2, TOY-CR-W6, TOY-CR-I3, TOY-CR-I6 | Single-project lesson: seen in 1 of 4 projects |
| Two-reviewer approval for pull requests | Early failure trap | ✓ Seen: APL-CR-I1 | – Not seen | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Pair front-end and back-end developers | Winning play | – Not seen | ✓ Seen: AVG-CR-W2 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Profile legacy data before estimating mapping | Early failure trap | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-CR-I2 | Single-project lesson: seen in 1 of 4 projects |
| Check dates in client-facing material | Early failure trap | ✓ Seen: APL-CR-I4 | – Not seen | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Plan release workload within normal working time | Early failure trap | – Not seen | – Not seen | ✓ Seen: JUR-CR-I6 | – Not seen | Single-project lesson: seen in 1 of 4 projects |

Text alternative:
- Learn the real work before writing stories: winning play and early failure trap, seen in APL, TOY, JUR (seen in 3 of 4 projects).
- Impact note and signed approval for every scope change: winning play and early failure trap, seen in APL, TOY, AVG, JUR (seen in 4 of 4 projects).
- Code freeze and cut-over checklist before each release: winning play and early failure trap, seen in TOY, AVG, JUR (seen in 3 of 4 projects).
- Testing joins each story from refinement: winning play and early failure trap, seen in APL, AVG, JUR (seen in 3 of 4 projects).
- Acceptance criteria with worked examples for every story: early failure trap, seen in AVG, APL (seen in 2 of 4 projects).
- Agree integration contracts and owners early: winning play and early failure trap, seen in AVG, APL (seen in 2 of 4 projects).
- Test environments that match production: winning play and early failure trap, seen in AVG, APL (seen in 2 of 4 projects).
- Load UAT test data before UAT starts: early failure trap, seen in AVG, TOY (seen in 2 of 4 projects).
- Book client tester time around business calendar peaks: early failure trap, seen in APL, TOY (seen in 2 of 4 projects).
- Shared defect severity guide and joint triage: winning play, seen in APL, AVG (seen in 2 of 4 projects).
- Rehearse rollback and run release incidents from one bridge call: winning play, seen in APL, TOY (seen in 2 of 4 projects).
- Prove the technical approach before committing: winning play and early failure trap, seen in APL, JUR (seen in 2 of 4 projects).
- Raise risks and slippage early, with an owner and a date: winning play and early failure trap, seen in APL, JUR (seen in 2 of 4 projects).
- Regional champions and enough user training: winning play and early failure trap, seen in TOY (seen in 1 of 4 projects).
- Two-reviewer approval for pull requests: early failure trap, seen in APL (seen in 1 of 4 projects).
- Pair front-end and back-end developers: winning play, seen in AVG (seen in 1 of 4 projects).
- Profile legacy data before estimating mapping: early failure trap, seen in TOY (seen in 1 of 4 projects).
- Check dates in client-facing material: early failure trap, seen in APL (seen in 1 of 4 projects).
- Plan release workload within normal working time: early failure trap, seen in JUR (seen in 1 of 4 projects).

## 3. Pattern cards
All cards: reported, not corroborated (reports-only mode). Phases are taken from the phase named at the start of each report item.

### Learn the real work before writing stories (Winning play and early failure trap)
- **What it is:** Spend time with real cases and real users before writing requirements; do not cut the requirements workshop short. Winning play in APL and TOY; early failure trap in JUR.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W1; TOY: TOY-CR-W1; JUR: JUR-CR-I1, JUR-CR-S
- **In their words:** "we worked through three real refund cases with client operations before writing stories" (APL-CR-W1); "a day spent beside users found 11 undocumented workarounds in the old system" (TOY-CR-W1); "The requirements workshop was cut to half a day." (JUR-CR-I1)
- **Early signal (early failure traps only):** First hint JUR-CR-I1 (Discovery); damage showed JUR-CR-S (phase not named: go-live about 16 weeks late). Early.
- **Differentiator check (winning plays, any label):** Passes: the winning play is not seen in JUR (largest go-live slip and largest budget variance); JUR shows only the early failure trap side.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Week 1: book at least one session walking through real cases with client users, or sitting beside them, before stories are written. Week 2: confirm the requirements workshop has its full planned time.

### Impact note and signed approval for every scope change (Winning play and early failure trap)
- **What it is:** Every change, however small, gets a short impact note and client sign-off before it enters the backlog. Winning play in APL and TOY; early failure trap in AVG and JUR.
- **Label:** Strong, seen in 4 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W4, APL-CR-S; TOY: TOY-CR-W3; AVG: AVG-CR-I4; JUR: JUR-CR-I3
- **In their words:** "every change request carried a short impact note (effort, date risk, what drops out)" (APL-CR-W4); "the custom report builder was dropped with the client's signed agreement and the impact noted" (TOY-CR-W3); "small changes went in after client staff messaged developers directly, with no estimate or test" (AVG-CR-I4); "the supplier view and regional exports were added without a formal estimate" (JUR-CR-I3)
- **Early signal (early failure traps only):** First hint AVG-CR-I4 and JUR-CR-I3 (Build); damage showed JUR-CR-S (phase not named). Not early (Build).
- **Differentiator check (winning plays, any label):** Passes: the winning play is not seen in JUR; JUR shows only the early failure trap side.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Week 1: agree a one-page change request form (effort, date risk, what drops out) and who signs it. Weeks 2 to 4: check that every addition agreed in a meeting appears in the change log.

### Code freeze and cut-over checklist before each release (Winning play and early failure trap)
- **What it is:** Freeze code a few working days before each cut-over and run a release checklist, with sign-off for any late change. Winning play in TOY and AVG; early failure trap in JUR and in TOY before its freeze was introduced.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** TOY: TOY-CR-W4, TOY-CR-I1; AVG: AVG-CR-W6; JUR: JUR-CR-I7
- **In their words:** "code freeze three working days before every cut-over, with a release checklist and sign-off for late changes" (TOY-CR-W4); "a cut-over checklist borrowed from another team gave a clean go-live" (AVG-CR-W6); "a late change merged two hours before go-live broke single sign-on. There was no code freeze." (JUR-CR-I7)
- **Early signal (early failure traps only):** First hint TOY-CR-I1 (Build); damage showed JUR-CR-I7 (Release). Not early (Build).
- **Differentiator check (winning plays, any label):** Passes: the winning play is not seen in JUR; JUR shows only the early failure trap side.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: put the code freeze date and the cut-over checklist into the release plan now, and agree who signs off a late change.

### Testing joins each story from refinement (Winning play and early failure trap)
- **What it is:** Test cases are written alongside each story and a story is done only when it passes; builds do not reach testing the night before review. Winning play in APL and AVG; early failure trap in JUR.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W3; AVG: AVG-CR-W3; JUR: JUR-CR-I5
- **In their words:** "QA joined refinement from the start and wrote test cases alongside each story" (APL-CR-W3); "a story was done only when it passed against the real stub" (AVG-CR-W3); "builds often reached QA the evening before sprint review, and regression testing was manual" (JUR-CR-I5)
- **Early signal (early failure traps only):** First hint JUR-CR-I5 (Build). Damage not separately reported. Not early (Build).
- **Differentiator check (winning plays, any label):** Passes: the winning play is not seen in JUR; JUR shows only the early failure trap side.
- **Counter-evidence:** APL-CR-I6: in APL, report exports still had no acceptance criteria and held all 3 production defects, although test cases were written alongside each story (APL-CR-W3).
- **What a new PM can check in weeks 1 to 4:** Week 2: confirm testing attends refinement and that the definition of done includes passing tests. Week 4: check when builds reach testing relative to sprint review.

### Acceptance criteria with worked examples for every story (Early failure trap)
- **What it is:** Stories without worked examples, or seen as too simple to need criteria, are read differently and let defects through.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** AVG: AVG-CR-I3; APL: APL-CR-I6
- **In their words:** "a profile story was read three different ways because its acceptance criteria had no worked examples" (AVG-CR-I3); "report exports had no acceptance criteria because they were seen as just a download" (APL-CR-I6)
- **Early signal (early failure traps only):** First hint AVG-CR-I3 (Build); damage showed APL-CR-I6 (Post Go-Live). Not early (Build).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 2 to 4: sample five stories, including exports and other "simple" ones, and check each has acceptance criteria with at least one worked example.

### Agree integration contracts and owners early (Winning play and early failure trap)
- **What it is:** Name an owner for every system and every join between teams, version the interface specifications, and test against real partner behaviour early. Winning play in AVG (contract-first specifications); early failure trap in AVG and APL.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** AVG: AVG-CR-W1, AVG-CR-I1, AVG-CR-I2, AVG-CR-I7, AVG-CR-S; APL: APL-CR-I2
- **In their words:** "contract-first API specifications for every integration, with a new specification version for any change" (AVG-CR-W1); "three system owners were still unknown at the start, and nobody owned the joins between teams until month five" (AVG-CR-I1); "mocked card network responses were far kinder than the real sandbox, so error handling arrived late" (APL-CR-I2)
- **Early signal (early failure traps only):** First hint AVG-CR-I1 (Discovery); damage showed AVG-CR-I7 (Post Go-Live: 5 of the 7 production defects at the billing join). Early.
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Week 1: list every external system with a named owner team and the owner of each join. Weeks 2 to 4: check no build starts against a specification still marked draft, and book a test against the real partner sandbox.

### Test environments that match production (Winning play and early failure trap)
- **What it is:** Keep test and staging environments close to production in versions, data shape and size, so test results can be trusted. Winning play in AVG; early failure trap in AVG and APL.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** AVG: AVG-CR-W4, AVG-CR-I5; APL: APL-CR-I5
- **In their words:** "environment versions were pinned so that local, QA and staging matched" (AVG-CR-W4); "a client escalation about slow pages turned out to be the test environment (debug logging and a tiny database), not the product" (AVG-CR-I5); "staging ran on a three-month-old snapshot, so the migration failed on a column that only production had" (APL-CR-I5)
- **Early signal (early failure traps only):** First hint AVG-CR-I5 (Build); damage showed APL-CR-I5 (Release: failed first release and rollback). Not early (Build).
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** AVG-CR-I5: AVG pinned environment versions (AVG-CR-W4) but its test environment still differed from production in logging and database size.
- **What a new PM can check in weeks 1 to 4:** Weeks 2 to 4: compare staging with production (versions, schema, data age and size) and set a refresh date for the staging data before the first rehearsal.

### Load UAT test data before UAT starts (Early failure trap)
- **What it is:** UAT is delayed or thin when test data is not ready on day one.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** AVG: AVG-CR-I6; TOY: TOY-CR-I4, TOY-CR-S
- **In their words:** "billing test data was not loaded, so UAT covered about a third of the cases" (AVG-CR-I6); "UAT start was delayed by test data availability. The masked extract was not ready" (TOY-CR-I4); "The delay came from a late start to UAT." (TOY-CR-S)
- **Early signal (early failure traps only):** First hint AVG-CR-I6 and TOY-CR-I4 (UAT); damage showed TOY-CR-S (go-live six weeks late). Not early (UAT).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: name who prepares each UAT data set (including masked extracts), with a ready date before UAT, and a backup if that person is away.

### Book client tester time around business calendar peaks (Early failure trap)
- **What it is:** Client testers are pulled away by month-end or year-end work, and UAT stretches.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-I3; TOY: TOY-CR-I5
- **In their words:** "two client testers were pulled onto month-end close, and the UAT window had to be extended by three days" (APL-CR-I3); "client testers were available only for half days during year-end" (TOY-CR-I5)
- **Early signal (early failure traps only):** First hint APL-CR-I3 and TOY-CR-I5 (UAT). Not early (UAT).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: check the planned UAT window against the client's month-end, quarter-end and year-end dates, and get tester days confirmed in writing.

### Shared defect severity guide and joint triage (Winning play)
- **What it is:** Agree one severity guide and triage defects jointly with the teams involved, to stop long disputes.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W6; AVG: AVG-CR-W5
- **In their words:** "a shared severity guide (if it touches money, it is High) ended long triage debates" (APL-CR-W6); "joint defect triage with billing and identity twice a week. Disputed defects fell from 14 to 3 in two weeks." (AVG-CR-W5)
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 2 to 4: draft a one-line severity rule with the client and set a regular triage slot with every partner team.

### Rehearse rollback and run release incidents from one bridge call (Winning play)
- **What it is:** Rehearse the rollback before cut-over, and have one person run the bridge call if it is needed, with a blameless write-up after.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W7; TOY: TOY-CR-W5
- **In their words:** "one person ran the bridge call during the rollback, and a blameless write-up followed within 48 hours" (APL-CR-W7); "rollback rehearsed twice before the region 3 cut-over" (TOY-CR-W5)
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: add rollback rehearsals to the release plan and agree who runs the bridge call.

### Prove the technical approach before committing (Winning play and early failure trap)
- **What it is:** Test the risky technical foundation early with a short spike, rather than deferring it until after the first release. Winning play in APL (spike first) and in JUR as a late fix (JUR-CR-W2); early failure trap in JUR.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W2; JUR: JUR-CR-I2, JUR-CR-W2
- **In their words:** "a two-day spike on the ledger service proved retry handling before we committed to an approach" (APL-CR-W2); "The data layer proposed in January was deferred until after the MVP." (JUR-CR-I2); "pausing new features for three sprints to put a proper data layer in stabilised performance" (JUR-CR-W2)
- **Early signal (early failure traps only):** First hint JUR-CR-I2 (Design); damage showed JUR-CR-W2 (Test: new features paused for three sprints). Early.
- **Differentiator check (winning plays, any label):** Common practice, not a differentiator, because also seen in JUR-CR-W2 (JUR has the largest go-live slip and largest budget variance). There JUR applied it late, as a fix.
- **Counter-evidence:** JUR-CR-W2: JUR also put in the data layer, but only mid-project.
- **What a new PM can check in weeks 1 to 4:** Week 2: list the riskiest technical assumptions and book a short spike for the top one before the approach is fixed.

### Raise risks and slippage early, with an owner and a date (Winning play and early failure trap)
- **What it is:** Take risks to steering with an owner and a target date, and make status reports show slippage as soon as it starts. Winning play in APL; early failure trap in JUR.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-W5; JUR: JUR-CR-I4
- **In their words:** "risks went to steering with an owner and a target date, including the card network sandbox delay" (APL-CR-W5); "status reporting could have flagged the slippage sooner" (JUR-CR-I4)
- **Early signal (early failure traps only):** First hint JUR-CR-I4 (Build). Not early (Build).
- **Differentiator check (winning plays, any label):** Passes: the winning play is not seen in JUR; JUR shows only the early failure trap side.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Week 2: set up the risk log with an owner and target date per risk, and add planned versus forecast dates to the first status report.

## 4. Single-project lessons

### Regional champions and enough user training (Winning play and early failure trap)
- **What it is:** Name a champion per user group and plan more than one training session, so concerns surface early and users adopt the new system. Both sides in TOY.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** TOY: TOY-CR-W2, TOY-CR-W6, TOY-CR-I3, TOY-CR-I6
- **In their words:** "one champion per region" (TOY-CR-W2); "regional champions answered most questions before they reached the project team" (TOY-CR-W6); "one training session per region was not enough" (TOY-CR-I6)
- **Early signal (early failure traps only):** First hint TOY-CR-I3 (Test); damage showed TOY-CR-I6 (Post Go-Live). Not early (Test).
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: ask the client to name a champion per user group, and plan training plus a refresher after go-live.

### Two-reviewer approval for pull requests (Early failure trap)
- **What it is:** Pull requests wait when only one reviewer can approve them.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-I1
- **In their words:** "pull requests waited two to three days for a single reviewer, until any two developers could approve" (APL-CR-I1)
- **Early signal (early failure traps only):** First hint APL-CR-I1 (Build). Not early (Build).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 2 to 4: check how long pull requests wait for review and that more than one person can approve.

### Pair front-end and back-end developers (Winning play)
- **What it is:** Pairing front-end and back-end work on the same story cut rework.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** AVG: AVG-CR-W2
- **In their words:** "pairing front-end and back-end developers roughly halved rework" (AVG-CR-W2)
- **Differentiator check (winning plays, any label):** Passes: not seen in JUR.
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 2 to 4: try pairing on the first story that spans front end and back end, and track rework.

### Profile legacy data before estimating mapping (Early failure trap)
- **What it is:** Data mapping overruns when the old system's data formats are found late.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** TOY: TOY-CR-I2
- **In their words:** "data mapping took twice the estimate because the old system stored dates in three formats" (TOY-CR-I2)
- **Early signal (early failure traps only):** First hint TOY-CR-I2 (Test). Not early (Test).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: run a profile of key legacy fields (dates, codes, free text) before the mapping estimate is agreed.

### Check dates in client-facing material (Early failure trap)
- **What it is:** A wrong go-live date reached a client board pack and had to be corrected.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** APL: APL-CR-I4
- **In their words:** "a client board pack quoted the wrong go-live date (11 July instead of 25 July) and had to be corrected" (APL-CR-I4)
- **Early signal (early failure traps only):** First hint APL-CR-I4 (UAT). Not early (UAT).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: keep one agreed source for key dates and check client-facing material against it before it goes out.

### Plan release workload within normal working time (Early failure trap)
- **What it is:** Repeated weekend work near release is a sign the plan has no slack left.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only).
- **Evidence:** JUR: JUR-CR-I6
- **In their words:** "the team worked several weekends in a row near release" (JUR-CR-I6)
- **Early signal (early failure traps only):** First hint JUR-CR-I6 (Release). Not early (Release).
- **Counter-evidence:** none found
- **What a new PM can check in weeks 1 to 4:** Weeks 1 to 4: check the release plan for slack, and watch for weekend work becoming routine.

## 5. Conflicts between closure reports and records
Not applicable: reports-only mode, no records to compare against.

| Closure report says | Records show | IDs |
|---|---|---|
| Not checked (no records.csv) | – | – |

## 6. Review section (PM to complete)
**Inputs used:** 4 closure reports, checked with scripts/check_reports.py (result: ALL SECTIONS PRESENT). Report items per project: APL 13 (7 went well, 6 could be improved), AVG 13 (6, 7), JUR 10 (3, 7), TOY 12 (6, 6), plus one summary each. Records per project: 0 (reports-only mode).
**Inputs missing or flawed:**
- JUR-CR-KF: Defects escaped to production blank ("(blank: not recorded)"), reported as found.
- TOY-CR-KF: Client satisfaction (1 to 5) blank ("(blank: not recorded)"), reported as found.
- JUR-CR-I3: the report says the change log (3 change requests) does not include all additions agreed in meetings, so JUR's change request figure may be incomplete.
- No missing sections in any report.
**Quotes relied on:** APL-CR-I1, APL-CR-I2, APL-CR-I3, APL-CR-I4, APL-CR-I5, APL-CR-I6, APL-CR-W1, APL-CR-W2, APL-CR-W3, APL-CR-W4, APL-CR-W5, APL-CR-W6, APL-CR-W7, AVG-CR-I1, AVG-CR-I3, AVG-CR-I4, AVG-CR-I5, AVG-CR-I6, AVG-CR-W1, AVG-CR-W2, AVG-CR-W3, AVG-CR-W4, AVG-CR-W5, AVG-CR-W6, JUR-CR-I1, JUR-CR-I2, JUR-CR-I3, JUR-CR-I4, JUR-CR-I5, JUR-CR-I6, JUR-CR-I7, JUR-CR-W2, TOY-CR-I2, TOY-CR-I4, TOY-CR-I5, TOY-CR-I6, TOY-CR-S, TOY-CR-W1, TOY-CR-W2, TOY-CR-W3, TOY-CR-W4, TOY-CR-W5, TOY-CR-W6
**Context or unknown:**
- Speaker groups: unknown for every pattern (closure reports do not say who raised each point).
- Phase of first signal is taken from the phase named in each report item; the exact dates are unknown.
- Damage linked to summaries (JUR-CR-S, TOY-CR-S, AVG-CR-S) is the report's own explanation, not checked against records.
- Tagged but not grouped into a pattern (too general to give a repeatable habit): JUR-CR-W1 (rapid early progress and strong initial client engagement), JUR-CR-W3 (team stayed responsive to the client). Context only.
- Team size per role is unknown in reports-only mode, so no role group is reported.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Learn the real work before writing stories | Strong (3 of 4) | | |
| Impact note and signed approval for every scope change | Strong (4 of 4) | | |
| Code freeze and cut-over checklist before each release | Strong (3 of 4) | | |
| Testing joins each story from refinement | Strong (3 of 4) | | |
| Acceptance criteria with worked examples for every story | Emerging (2 of 4) | | |
| Agree integration contracts and owners early | Emerging (2 of 4) | | |
| Test environments that match production | Emerging (2 of 4) | | |
| Load UAT test data before UAT starts | Emerging (2 of 4) | | |
| Book client tester time around business calendar peaks | Emerging (2 of 4) | | |
| Shared defect severity guide and joint triage | Emerging (2 of 4) | | |
| Rehearse rollback and run release incidents from one bridge call | Emerging (2 of 4) | | |
| Prove the technical approach before committing | Emerging (2 of 4) | | |
| Raise risks and slippage early, with an owner and a date | Emerging (2 of 4) | | |
| Regional champions and enough user training | Single-project lesson (1 of 4) | | |
| Two-reviewer approval for pull requests | Single-project lesson (1 of 4) | | |
| Pair front-end and back-end developers | Single-project lesson (1 of 4) | | |
| Profile legacy data before estimating mapping | Single-project lesson (1 of 4) | | |
| Check dates in client-facing material | Single-project lesson (1 of 4) | | |
| Plan release workload within normal working time | Single-project lesson (1 of 4) | | |

Reviewed by: ____ Date: ____
