# Plays and traps: draft for PM review

Data used: APL_apollo_13_closure_report.md, AVG_avengers_closure_report.md, JUR_jurassic_park_closure_report.md, TOY_toy_story_closure_report.md. Run date: 2026-12-18. Projects: 4. Records: 0 (reports-only mode: 18 report items plus summaries and key figures).
Status: DRAFT. Nothing here goes into the library until a PM confirms it in the review section.
Mode: reports-only. Every lesson below is **reported, not corroborated**: it comes from a closure report, with no discussion record behind it.
Synthetic data: illustration only, not evidence.

- **Winning play:** a habit that helped a past project and is worth repeating.
- **Early failure trap:** a warning sign that showed up before the damage. Spot it early and act.

Input checks were done by reading the files, as Python was not available. All four reports have a project code and the sections Summary, Key figures, What went well and What could be improved.

## 1. Project baselines
| Project | Go-live slip (days) | Budget variance (k, %) | Change requests | UAT defects | Escaped defects | CSAT | Source |
|---|---|---|---|---|---|---|---|
| APL (Apollo 13) | 3 (2025-07-25 to 2025-07-28) | +26, +6.2% (420 to 446) | 6 | 41 | 3 | 4.4 | APL-CR-KF |
| AVG (Avengers) | 28 (2025-10-31 to 2025-11-28) | +58, +9.5% (610 to 668) | 9 | 63 | 7 | 3.9 | AVG-CR-KF |
| JUR (Jurassic Park) | 109 (2025-06-30 to 2025-10-17) | +132, +34.7% (380 to 512) | 3 | 118 | unknown (blank in report) | 2.8 | JUR-CR-KF |
| TOY (Toy Story) | 42 (2025-12-19 to 2026-01-30) | +21, +6.0% (350 to 371) | 4 | 37 | 4 | unknown (blank in report) | TOY-CR-KF |

Slip in days and variance in percent were worked out from the planned and actual figures in each Key figures table. Exact percentages: APL 6.19%, AVG 9.51%, JUR 34.74%, TOY 6.00%.

Largest go-live slip: JUR. Largest budget variance: JUR. Both figures are present for all 4 projects, so the differentiator check can run and is not provisional.

## 2. Evidence matrix
Symbols: ✓ seen, – not seen.
| Pattern | Type | APL | AVG | JUR | TOY | Label |
|---|---|---|---|---|---|---|
| Test data and environments not ready or not like production | Early failure trap | ✓ Seen: APL-CR-I1 | ✓ Seen: AVG-CR-I2 | – Not seen | ✓ Seen: TOY-CR-I1 | Strong: seen in 3 of 4 projects |
| Rehearse the release and keep a way back | Winning play | ✓ Seen: APL-CR-W3, APL-CR-S | ✓ Seen: AVG-CR-W3 | – Not seen | ✓ Seen: TOY-CR-W2, TOY-CR-W1 | Strong: seen in 3 of 4 projects |
| Requirements still moving or not specified in detail | Early failure trap | ✓ Seen: APL-CR-I2 | – Not seen | ✓ Seen: JUR-CR-I1, JUR-CR-S | – Not seen | Emerging: seen in 2 of 4 projects |
| Regular walkthroughs with the client's operations users | Winning play | ✓ Seen: APL-CR-W1 | – Not seen | ✓ Seen: JUR-CR-W1 | – Not seen | Emerging: seen in 2 of 4 projects |
| Prove risky technical choices before committing | Winning play and early failure trap | ✓ Seen (winning play): APL-CR-W2 | – Not seen | ✓ Seen (early failure trap): JUR-CR-I2 | – Not seen | Emerging: seen in 2 of 4 projects |
| Clear integration owners and agreed interfaces with partner teams | Winning play and early failure trap | – Not seen | ✓ Seen: AVG-CR-I1, AVG-CR-S, AVG-CR-W1, AVG-CR-W2 | – Not seen | – Not seen | Single-project lesson: seen in 1 of 4 projects |
| Too little user support after go-live | Early failure trap | – Not seen | – Not seen | – Not seen | ✓ Seen: TOY-CR-I2 | Single-project lesson: seen in 1 of 4 projects |

Text alternative:
- Test data and environments not ready or not like production: early failure trap, seen in APL, AVG and TOY.
- Rehearse the release and keep a way back: winning play, seen in APL, AVG and TOY.
- Requirements still moving or not specified in detail: early failure trap, seen in APL and JUR.
- Regular walkthroughs with the client's operations users: winning play, seen in APL and JUR.
- Prove risky technical choices before committing: winning play in APL, early failure trap in JUR.
- Clear integration owners and agreed interfaces with partner teams: winning play and early failure trap, seen in AVG only.
- Too little user support after go-live: early failure trap, seen in TOY only.

## 3. Pattern cards

### Test data and environments not ready or not like production (Early failure trap)
- **What it is:** test data or environments that arrive late or do not behave like production.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** APL-CR-I1; AVG-CR-I2; TOY-CR-I1
- **In their words:** "Staging data was not representative of production." (APL-CR-I1); "UAT start was delayed by test data availability." (TOY-CR-I1); "An environment-related performance scare cost three days." (AVG-CR-I2)
- **Early signal:** Phase of first signal: unknown (closure report only). The damage showed in Test and UAT. Not shown to be early.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** ask where test and UAT data will come from, who provides it and the date it must be ready. Ask how staging differs from production and put each gap on the risk log.

### Rehearse the release and keep a way back (Winning play)
- **What it is:** plan the cut-over, rehearse the rollback and agree incident handling before release day.
- **Label:** Strong, seen in 3 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** APL-CR-W3, APL-CR-S; AVG-CR-W3; TOY-CR-W2, TOY-CR-W1
- **In their words:** "Rehearsed rollback before each cut-over." (TOY-CR-W2); "Clean cut-over on go-live day." (AVG-CR-W3); "Structured incident handling and a blameless review after the release-night failure." (APL-CR-W3); "Region-by-region rollout with parallel runs and regional champions." (TOY-CR-W1)
- **Differentiator check:** passes. Not seen in JUR, the project with the largest go-live slip and budget variance. Context: APL and AVG still went live late (3 and 28 days), so this protects release day, not the whole schedule.
- **Counter-evidence:** APL-CR-S: "following a failed first release attempt that was rolled back and recovered within the release weekend". The rollback limited the damage; it did not prevent the failure.
- **What a new PM can check in weeks 1 to 4:** before the release date is fixed, ask for the cut-over plan and a rollback rehearsed at least once. Agree who decides to roll back.

### Requirements still moving or not specified in detail (Early failure trap)
- **What it is:** requirements that keep changing, or outputs nobody specified in detail.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** APL-CR-I2; JUR-CR-I1, JUR-CR-S
- **In their words:** "Requirements evolved during delivery." (JUR-CR-I1); "Reporting exports were under-specified and produced the only production defects." (APL-CR-I2); "Timelines were affected by evolving business requirements." (JUR-CR-S)
- **Early signal:** Phase of first signal: unknown (closure report only). Damage: JUR went live 109 days late and +34.7% over budget (JUR-CR-KF); APL's escaped defects (3, APL-CR-KF) came from the exports. Not shown to be early.
- **Counter-evidence:** JUR-CR-W2 reports "Team remained responsive to the client throughout." as a strength. **Context:** JUR logged 3 change requests (JUR-CR-KF), the fewest of the four, although its requirements evolved. Whether changes went through change control is **unknown**.
- **What a new PM can check in weeks 1 to 4:** list outputs nobody has specified in detail (reports, exports, integrations) and agree each with a worked example. Log every change as a change request.

### Regular walkthroughs with the client's operations users (Winning play)
- **What it is:** walk through the work with the people who will use it, early and often.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** APL-CR-W1; JUR-CR-W1
- **In their words:** "Early, frequent walkthroughs with client operations." (APL-CR-W1); "Rapid early progress and strong initial client engagement." (JUR-CR-W1)
- **Differentiator check:** common practice, not a differentiator, because also seen in JUR.
- **Counter-evidence:** JUR had strong early engagement and still overran most. APL says "frequent"; JUR says "initial". Whether JUR kept engagement up is **unknown**.
- **What a new PM can check in weeks 1 to 4:** book walkthroughs with the client's operations users from week 1 on a fixed cadence through build, not only at the start.

### Prove risky technical choices before committing (Winning play and early failure trap)
- **What it is:** test the riskiest technical part with a short spike before choosing an approach. APL shows the winning play; JUR shows the early failure trap.
- **Label:** Emerging, seen in 2 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** APL-CR-W2 (winning play); JUR-CR-I2 (early failure trap)
- **In their words:** "Design spike on the ledger service before committing to an approach." (APL-CR-W2); "Technical foundations required additional investment mid-project." (JUR-CR-I2)
- **Early signal:** Phase of first signal: unknown (closure report only). Damage showed mid-project in JUR. Not shown to be early.
- **Differentiator check:** passes. The winning play side is not seen in JUR.
- **Counter-evidence:** none found. **Context:** linking JUR's mid-project investment to a missing spike is our grouping; the JUR report does not say so.
- **What a new PM can check in weeks 1 to 4:** ask the team to name the one or two riskiest technical parts and run a short spike on each before design sign-off.

## 4. Single-project lessons

### Clear integration owners and agreed interfaces with partner teams (Winning play and early failure trap)
- **What it is:** name an owner for every integration and agree the interface before build. AVG shows both sides.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** AVG-CR-I1, AVG-CR-S (early failure trap); AVG-CR-W1, AVG-CR-W2 (winning play)
- **In their words:** "Integration ownership across teams was unclear for the first five months." (AVG-CR-I1); "Delays came mainly from dependencies on partner teams for billing and identity." (AVG-CR-S); "Contract-first API specifications." (AVG-CR-W1); "Joint defect triage with partner teams once introduced." (AVG-CR-W2)
- **Early signal:** Phase of first signal: unknown (closure report only). AVG went live 28 days late (AVG-CR-KF).
- **Differentiator check:** passes. Not seen in JUR.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** list every partner team and system, name an owner on each side, agree the interface specification before build, and set up joint defect triage from the first test cycle.

### Too little user support after go-live (Early failure trap)
- **What it is:** training and support after go-live that is lighter than users need.
- **Label:** Single-project lesson, seen in 1 of 4 projects. Speaker groups: unknown (closure report only). Reported, not corroborated.
- **Evidence:** TOY-CR-I2
- **In their words:** "Post go-live training support was lighter than users needed." (TOY-CR-I2)
- **Early signal:** Phase of first signal: unknown (closure report only). Damage showed in Post Go-Live.
- **Counter-evidence:** none found.
- **What a new PM can check in weeks 1 to 4:** agree how many weeks of training and floor support users get after go-live, who provides it, and how users ask for help.

## 5. Conflicts between closure reports and records
Not checked: this step needs discussion records (full mode only).

| Closure report says | Records show | IDs |
|---|---|---|
| Not applicable in reports-only mode | | |

## 6. Review section (PM to complete)
**Inputs used:** 4 closure reports: APL (3 went well, 2 could be improved), AVG (3, 2), JUR (2, 2), TOY (2, 2), plus each Summary and Key figures table. No discussion records.
**Inputs missing or flawed:**
- JUR-CR-KF: Defects escaped to production is blank ("(blank: not recorded)"). Reported as found.
- TOY-CR-KF: Client satisfaction (1 to 5) is blank ("(blank: not recorded)"). Reported as found.
- No missing sections or project codes. Checks done by reading the files (Python not available).
**Quotes relied on:** APL-CR-S, APL-CR-W1, APL-CR-W2, APL-CR-W3, APL-CR-I1, APL-CR-I2, AVG-CR-S, AVG-CR-W1, AVG-CR-W2, AVG-CR-W3, AVG-CR-I1, AVG-CR-I2, JUR-CR-S, JUR-CR-W1, JUR-CR-W2, JUR-CR-I1, JUR-CR-I2, TOY-CR-W1, TOY-CR-W2, TOY-CR-I1, TOY-CR-I2
**Context or unknown:**
- Phase of first signal for every early failure trap: unknown (closure report only).
- Speaker groups for every pattern: unknown (closure report only).
- Whether JUR's evolving requirements went through change control: unknown.
- Linking JUR-CR-I2 to a missing design spike: context (our grouping).
- Grouping JUR-CR-W1 ("strong initial client engagement") with APL-CR-W1 ("frequent walkthroughs"): context; the PM may judge them different habits, which would make walkthroughs a single-project lesson that passes the differentiator check.
- Phase placement of each pattern (Discovery, Design, Test, Release, Post Go-Live) is our reading of the report text.

| Pattern | Claude's label | PM decision (Confirm / Override / Remove) | PM note |
|---|---|---|---|
| Test data and environments not ready or not like production | Strong | | |
| Rehearse the release and keep a way back | Strong | | |
| Requirements still moving or not specified in detail | Emerging | | |
| Regular walkthroughs with the client's operations users | Emerging (common practice, not a differentiator) | | |
| Prove risky technical choices before committing | Emerging | | |
| Clear integration owners and agreed interfaces with partner teams | Single-project lesson | | |
| Too little user support after go-live | Single-project lesson | | |

Reviewed by: <role, not name> Date: <YYYY-MM-DD>
