# Plays and traps: draft for PM review

> **SYNTHETIC DATA: illustration only, not evidence.**

Data used: 4 closure reports (APL_apollo_13, AVG_avengers, JUR_jurassic_park, TOY_toy_story). Run date: 2026-12-18. Projects: 4. Records: 0 (reports-only mode; 50 closure report items cited by reference ID).
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.

**Mode: reports-only.** Every lesson below is **reported, not corroborated**: it comes from a closure report only, with no discussion records behind it. Speaker groups are unknown in this mode.

- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

Reference IDs: `<CODE>-CR-W<n>` = "What went well" item n; `<CODE>-CR-I<n>` = "What could be improved" item n; `<CODE>-CR-KF` = Key figures table.

## 1. Project baselines

| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|---|
| APL Apollo 13 | 3 (2025-07-25 → 2025-07-28) | +26, +6.2% (420 → 446) | 6 | 41 | 3 | 4.4 | APL-CR-KF |
| AVG Avengers | 28 (2025-10-31 → 2025-11-28) | +58, +9.5% (610 → 668) | 9 | 63 | 7 | 3.9 | AVG-CR-KF |
| JUR Jurassic Park | 109 (2025-06-30 → 2025-10-17) | +132, +34.7% (380 → 512) | 3 | 118 | unknown (blank: not recorded) | 2.8 | JUR-CR-KF |
| TOY Toy Story | 42 (2025-12-19 → 2026-01-30) | +21, +6.0% (350 → 371) | 4 | 37 | 4 | unknown (blank: not recorded) | TOY-CR-KF |

Largest go-live slip: JUR. Largest budget variance: JUR. Slip and budget are present for all 4 projects, so the differentiator check is possible and not provisional.

Note: JUR's 3 logged change requests understate scope change; the report says "the team counted more additions agreed in meetings" (JUR-CR-I3).

## 2. Evidence matrix

Symbols: ✓ seen, – not seen.

| # | Pattern | Type | APL | AVG | JUR | TOY | Label |
|---|---|---|---|---|---|---|---|
| 5 | Put every change through a signed impact note | Both | ✓ W4 | ✓ I4 | ✓ I3 | ✓ W3 | Strong: seen in 4 of 4 |
| 1 | Learn from real cases before writing requirements | Both | ✓ W1 | – | ✓ I1 | ✓ W1 | Strong: seen in 3 of 4 |
| 6 | Bring QA in from the first story | Both | ✓ W3, W6 | ✓ W3 | ✓ I5 | – | Strong: seen in 3 of 4 |
| 10 | Lock UAT testers and test data before UAT starts | Early failure trap | ✓ I3 | ✓ I6 | – | ✓ I4, I5 | Strong: seen in 3 of 4 |
| 12 | Prepare the cut-over and rollback in advance | Winning play | ✓ W7 | ✓ W6 | – | ✓ W5 | Strong: seen in 3 of 4 |
| 2 | Name an owner for every dependency and cross-team join | Both | ✓ W5 | ✓ I1, I7, W5 | – | – | Emerging: 2 of 4 |
| 3 | Prove the risky technical piece before committing | Both | ✓ W2 | – | ✓ I2, W2 | – | Emerging: 2 of 4 |
| 4 | Build against agreed specs and realistic integration behaviour | Both | ✓ I2 | ✓ W1, I2 | – | – | Emerging: 2 of 4 |
| 7 | Acceptance criteria with worked examples, even for simple stories | Early failure trap | ✓ I6 | ✓ I3 | – | – | Emerging: 2 of 4 |
| 8 | Keep test and staging environments like production | Both | ✓ I5 | ✓ W4, I5 | – | – | Emerging: 2 of 4 |
| 9 | Report dates and slippage from one checked source | Early failure trap | ✓ I4 | – | ✓ I4 | – | Emerging: 2 of 4 |
| 11 | Freeze code before go-live and control late changes | Both | – | – | ✓ I7 | ✓ W4, I1 | Emerging: 2 of 4 |
| 13–18 | Six single-project lessons (section 4) | | | | | | Single-project lesson |

Text alternative: Signed change impact notes, seen in all four. Real-case discovery, QA from the first story, UAT readiness, and cut-over and rollback prep, each seen in three. Seven further lessons seen in two projects, and six seen once.

## 3. Pattern cards

### 1. Learn from real cases before writing requirements (Winning play and early failure trap)
- **What it is:** Walk through real cases with client users, or sit beside them, before writing stories.
- **Label:** Strong, seen in 3 of 4 projects. Winning play side: APL, TOY. Trap side: JUR. Speaker groups: unknown (closure report only).
- **Evidence:** APL-CR-W1; JUR-CR-I1; TOY-CR-W1
- **In their words:** "we worked through three real refund cases with client operations before writing stories" (APL-CR-W1); "a day spent beside users found 11 undocumented workarounds in the old system" (TOY-CR-W1); "The requirements workshop was cut to half a day." (JUR-CR-I1)
- **Early signal:** Discovery (JUR-CR-I1), as named in the report. Early.
- **Differentiator check:** passes (winning play side not seen in JUR).
- **Counter-evidence:** JUR reports "strong initial client engagement" (JUR-CR-W1): goodwill alone did not stop requirements moving.
- **What a new PM can check in weeks 1 to 4:** Book at least one session where client users walk through real cases before stories are written; if discovery time is cut, log it as a risk.

### 2. Name an owner for every dependency and cross-team join (Both)
- **What it is:** Every system, partner team and cross-team join has a named owner; risks go to steering with owner and date.
- **Label:** Emerging, seen in 2 of 4 projects (play: APL, AVG later; trap: AVG).
- **Evidence:** APL-CR-W5; AVG-CR-I1, AVG-CR-I7, AVG-CR-W5
- **In their words:** "nobody owned the joins between teams until month five" (AVG-CR-I1); "5 of the 7 production defects were at the billing join" (AVG-CR-I7)
- **Early signal:** Discovery (AVG-CR-I1). Early.
- **Differentiator check:** passes.
- **Counter-evidence:** none found.
- **Weeks 1 to 4:** List every system and partner team; any without an owner goes to steering as a risk with owner and target date.

### 3. Prove the risky technical piece before committing (Both)
- **What it is:** Time-boxed spike on the riskiest part before choosing an approach; do not defer foundations past the MVP.
- **Label:** Emerging, 2 of 4 (play: APL; trap: JUR).
- **Evidence:** APL-CR-W2; JUR-CR-I2, JUR-CR-W2
- **In their words:** "a two-day spike on the ledger service proved retry handling before we committed to an approach" (APL-CR-W2); "The data layer proposed in January was deferred until after the MVP." (JUR-CR-I2)
- **Early signal:** Design (JUR-CR-I2). Early.
- **Differentiator check:** passes.
- **Counter-evidence:** JUR lists the three-sprint pause to add the data layer as going well (JUR-CR-W2): the late fix worked, at a cost.
- **Weeks 1 to 4:** Ask the tech lead which piece could sink the project and agree a spike before design sign-off.

### 4. Build against agreed specs and realistic integration behaviour (Both)
- **What it is:** Versioned, agreed contracts per integration; test against behaviour close to the real partner system.
- **Label:** Emerging, 2 of 4 (play: AVG; trap: APL, AVG).
- **Evidence:** APL-CR-I2; AVG-CR-W1, AVG-CR-I2
- **In their words:** "mocked card network responses were far kinder than the real sandbox, so error handling arrived late" (APL-CR-I2); "we built against an identity specification still marked draft" (AVG-CR-I2)
- **Early signal:** Design (AVG-CR-I2). Early.
- **Differentiator check:** passes.
- **Counter-evidence:** none found.
- **Weeks 1 to 4:** For each integration, record spec status and whether tests use a real sandbox or only mocks.

### 5. Put every change through a signed impact note (Both)
- **What it is:** Effort, date risk and what drops out, signed by the sponsor before the backlog.
- **Label:** Strong, 4 of 4 (play: APL, TOY; trap: AVG, JUR).
- **Evidence:** APL-CR-W4; AVG-CR-I4; JUR-CR-I3; TOY-CR-W3
- **In their words:** "every change request carried a short impact note (effort, date risk, what drops out), and the sponsor signed it before it reached the backlog" (APL-CR-W4); "the supplier view and regional exports were added without a formal estimate" (JUR-CR-I3)
- **Early signal:** Build (AVG-CR-I4, JUR-CR-I3). Not early.
- **Differentiator check:** passes.
- **Counter-evidence:** none found.
- **Weeks 1 to 4:** Set up a one-page change form; compare the change log with meeting notes weekly.

### 6. Bring QA in from the first story (Both)
- **What it is:** QA in refinement, test cases alongside stories, definition of done and severity guide agreed with QA.
- **Label:** Strong, 3 of 4 (play: APL, AVG; trap: JUR).
- **Evidence:** APL-CR-W3, APL-CR-W6; AVG-CR-W3; JUR-CR-I5
- **In their words:** "QA joined refinement from the start and wrote test cases alongside each story" (APL-CR-W3); "builds often reached QA the evening before sprint review, and regression testing was manual" (JUR-CR-I5)
- **Early signal:** Build (JUR-CR-I5). Not early.
- **Differentiator check:** passes.
- **Counter-evidence:** APL had QA from the start yet all 3 production defects were in exports with no acceptance criteria (APL-CR-I6).
- **Weeks 1 to 4:** Confirm QA attends refinement and the definition of done is written and agreed with QA.

### 7. Acceptance criteria with worked examples, even for simple stories (Early failure trap)
- **Label:** Emerging, 2 of 4 (APL, AVG).
- **Evidence / words:** "report exports had no acceptance criteria because they were seen as just a download. All 3 production defects were in the exports." (APL-CR-I6); "a profile story was read three different ways because its acceptance criteria had no worked examples" (AVG-CR-I3)
- **Early signal:** Build. Not early. **Counter-evidence:** none found.
- **Weeks 1 to 4:** Scan the backlog for stories with no criteria or no worked example, especially exports and reports.

### 8. Keep test and staging environments like production (Both)
- **Label:** Emerging, 2 of 4 (play: AVG; trap: APL, AVG).
- **Evidence / words:** "staging ran on a three-month-old snapshot, so the migration failed on a column that only production had" (APL-CR-I5); "environment versions were pinned so that local, QA and staging matched" (AVG-CR-W4); AVG-CR-I5.
- **Early signal:** Build (AVG-CR-I5). Not early. **Differentiator:** passes. **Counter-evidence:** none found.
- **Weeks 1 to 4:** Ask when staging was last refreshed and whether versions match; tell the client which environment is fit for performance checks.

### 9. Report dates and slippage from one checked source (Early failure trap)
- **Label:** Emerging, 2 of 4 (APL, JUR).
- **Evidence / words:** "status reporting could have flagged the slippage sooner" (JUR-CR-I4); "a client board pack quoted the wrong go-live date (11 July instead of 25 July) and had to be corrected" (APL-CR-I4)
- **Early signal:** Build. Not early. **Counter-evidence:** none found. Grouping these two items is Claude's judgement: PM to confirm.
- **Weeks 1 to 4:** Keep one dated milestone source; show planned and forecast side by side in weekly status.

### 10. Lock UAT testers and test data before UAT starts (Early failure trap)
- **Label:** Strong, 3 of 4 (APL, AVG, TOY).
- **Evidence / words:** "two client testers were pulled onto month-end close, and the UAT window had to be extended by three days" (APL-CR-I3); "billing test data was not loaded, so UAT covered about a third of the cases" (AVG-CR-I6); "UAT start was delayed by test data availability" (TOY-CR-I4); TOY-CR-I5.
- **Early signal:** UAT, as reported. Not early (the cause likely started earlier: **unknown**).
- **Counter-evidence:** none found.
- **Weeks 1 to 4:** Check UAT dates against the client's month-end and year-end calendar; name testers and the data owner with a load date.

### 11. Freeze code before go-live and control late changes (Both)
- **Label:** Emerging, 2 of 4 (play: TOY; trap: JUR, TOY before the freeze).
- **Evidence / words:** "a late change merged two hours before go-live broke single sign-on. There was no code freeze." (JUR-CR-I7); "code freeze three working days before every cut-over, with a release checklist and sign-off for late changes" (TOY-CR-W4); TOY-CR-I1.
- **Early signal:** Build (TOY-CR-I1). Not early. **Differentiator:** passes. **Counter-evidence:** none found.
- **Weeks 1 to 4:** Put the freeze date in the release plan and agree who signs off late changes.

### 12. Prepare the cut-over and rollback in advance (Winning play)
- **Label:** Strong, 3 of 4 (APL, AVG, TOY).
- **Evidence / words:** "a cut-over checklist borrowed from another team gave a clean go-live" (AVG-CR-W6); "rollback rehearsed twice before the region 3 cut-over" (TOY-CR-W5); "one person ran the bridge call during the rollback, and a blameless write-up followed within 48 hours" (APL-CR-W7)
- **Differentiator check:** passes (not seen in JUR).
- **Counter-evidence:** APL still had a failed first release from a stale staging snapshot (APL-CR-I5): preparation sped recovery, it did not prevent failure.
- **Weeks 1 to 4:** Ask for the cut-over checklist and rollback plan; book a rehearsal.

## 4. Single-project lessons

| # | Name | Type | Evidence | Phase | Check in weeks 1 to 4 |
|---|---|---|---|---|---|
| 13 | Plan training and local champions for adoption | Both | TOY-CR-W2, W6, I3, I6 | Design | Ask who the champion is per user group and how many training sessions, including a refresher. |
| 14 | Profile legacy data before estimating migration | Early failure trap | TOY-CR-I2 | Test (first signal Test, not early) | Get a sample of real legacy data before fixing the migration estimate. |
| 15 | Let any two developers approve pull requests | Both | APL-CR-I1 | Build | Ask how long pull requests wait and whether review depends on one person. |
| 16 | Pair front-end and back-end developers | Winning play | AVG-CR-W2 | Build | Ask whether front-end and back-end work on a story is paired or handed over. |
| 17 | Plan release workload to avoid repeated weekend work | Early failure trap | JUR-CR-I6 | Release | Treat planned weekend work as a sign of slip; re-plan with the sponsor. |
| 18 | Early momentum and client responsiveness | Winning play | JUR-CR-W1, W3 | Build | **Common practice, not a differentiator:** seen only in JUR, the project that overran most. Do not read early speed or a happy client as on-track. |

Counter-evidence for all six: none found.

## 5. Conflicts between closure reports and records

Not applicable: reports-only mode (no records to compare). One internal tension is noted: JUR's summary says "Timelines were affected by evolving business requirements" (JUR-CR-S), while its own improvement items point to choices the team made (half-day workshop JUR-CR-I1, deferred data layer JUR-CR-I2, unestimated additions JUR-CR-I3). **Context**, for PM judgement.

## 6. Review section (PM to complete)

**Inputs used:** 4 closure reports; all four sections present in each (check_reports.py: ALL SECTIONS PRESENT). Items: APL 7 went well + 6 improved; AVG 6 + 7; JUR 3 + 7; TOY 6 + 6. Every item is tagged to a pattern.
**Inputs missing or flawed:** JUR-CR-KF defects escaped to production: blank, not recorded. TOY-CR-KF client satisfaction: blank, not recorded. JUR change requests (3) likely understate changes (JUR-CR-I3). No discussion records or project table used, so speaker groups, dates of first signals and corroboration are unknown.
**Quotes relied on:** APL-CR-W1, W2, W3, W4, W7, I1, I2, I3, I4, I5, I6; AVG-CR-W1, W2, W4, W6, I1, I2, I3, I4, I5, I6, I7; JUR-CR-W1, W3, I1, I2, I3, I4, I5, I6, I7; TOY-CR-W1, W3, W4, W5, W6, I2, I3, I4, I5, I6.
**Context or unknown:** Phases are taken from the label on each report item, which shows where it was reported, not necessarily when it first appeared. Grouping of #9 (two different status problems) and #12 (APL-CR-W7 is recovery rather than rehearsal) is Claude's judgement.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| 1 Learn from real cases before writing requirements | Strong | | |
| 2 Name an owner for every dependency and cross-team join | Emerging | | |
| 3 Prove the risky technical piece before committing | Emerging | | |
| 4 Build against agreed specs and realistic integration behaviour | Emerging | | |
| 5 Put every change through a signed impact note | Strong | | |
| 6 Bring QA in from the first story | Strong | | |
| 7 Acceptance criteria with worked examples | Emerging | | |
| 8 Keep test and staging environments like production | Emerging | | |
| 9 Report dates and slippage from one checked source | Emerging | | |
| 10 Lock UAT testers and test data before UAT starts | Strong | | |
| 11 Freeze code before go-live and control late changes | Emerging | | |
| 12 Prepare the cut-over and rollback in advance | Strong | | |
| 13–18 Single-project lessons | Single-project lesson | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
