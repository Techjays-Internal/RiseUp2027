> **SYNTHETIC DATA: illustration only, not evidence.**

# Evaluation of the plays-and-traps skill

Run date: 2026-12-17. Skill: `skill/plays-and-traps.zip`. Answer key: `data/answer_key/` (opened only after every output below was saved).

## What was tested

| Case | Inputs | Purpose | Output |
|---|---|---|---|
| 1. Full blind run | 4 projects, 128 records, 4 closure reports | Score the skill's own output against the planted patterns | `case1_full_blind/output.md` |
| 2. Holdout | APL, AVG, JUR only; TOY records given afterwards | Check whether patterns found in 3 projects hold in a 4th | `case2_holdout/output.md`, `case2_holdout/output_holdout_check.md` |
| 3. Messy inputs | JUR and TOY; JUR go-live blanked, TOY team size in conflict with its role counts, no TOY closure report | Check that gaps are flagged, not filled | `case3_messy/output.md` |

Each case folder holds the exact prompt (`prompt.md`), the inputs used and the raw script output (`script_output.txt`).

## Circularity, and how it was reduced

Claude generated the sample data and the answer key, and Claude ran the skill. A match could therefore reflect Claude recognising its own writing rather than the skill working. Steps taken to reduce this:

- The skill was written by a session that had not opened the answer key.
- Each run was done by a separate, fresh session that was told never to open `data/`. It was given only the skill and that case's inputs.
- The answer key was opened only after all outputs and checks were saved.
- The first holdout run was **void**: the same session had already read all TOY records in case 1. It is kept in `case2_holdout/run1_compromised/` for transparency and was rerun in a clean session that never saw TOY.

The risk is reduced, not removed. The only full answer is real closure data from projects Claude has not seen.

## Blind test: case 1 against the answer key

The answer key plants 20 patterns (9 plays, 11 traps), 1 false alarm, 1 miss and 3 conflicts.

| Code | Planted pattern | Found? | Skill's pattern and label | Note |
|---|---|---|---|---|
| W1 | Validate early with real users and examples | Hit | "Walk through real cases before writing stories" (Strong) and "Early clickable walkthroughs with the client" (Emerging) | Split into two cards |
| W2 | Prove risky design choices first | Hit | "Prove the risky technical part in Design" (Emerging, APL and AVG) | Same projects as planted |
| W3 | Calm incident handling | Partial | "One incident lead and a no-fault write-up" (Single-project, APL) | TOY-R-024 (rehearsed rollback) went to the code freeze card, so the label is one level lower than planted |
| W4 | QA involved from refinement, shared definition of done | Partial | "Testing joins refinement and shares the Definition of Done" (Emerging, APL and AVG) | JUR-R-034 was read as a closure-time commitment and placed in a trap card |
| W5 | Honest status reporting with owners and dates | Hit | "Quick, open updates to the client when things go wrong" (Strong) | Correctly flagged "common practice, not a differentiator" because JUR shows it too |
| W6 | Impact-assessed change control | Hit | "Impact note and sponsor sign-off for every change" (Strong, APL, AVG, TOY) | Same projects as planted |
| W7 | Named owner for cross-team integration | Hit | "One owner for every integration join" (Play and trap, AVG) | Merged with T4 |
| W8 | Phased rollout with champions | Hit | Two single-project cards (champions; region-by-region rollout) | Split into two cards |
| W9 | Code freeze before release | Hit | "Code freeze and release checklist before cut-over" (Emerging, AVG and TOY) | Broader than planted |
| T1 | Scope accepted in meetings without estimate | Hit | "Saying yes to new scope without an estimate" (Emerging, AVG and JUR) | Same projects as planted |
| T2 | Green status, red underneath | Hit | "Status stays green while problems grow" (Emerging, JUR and TOY) | Also caught the TOY case (see M1) |
| T3 | Test data and environments not owned or not like production | Hit | "Waiting on other teams for access, data or APIs" (Strong) and "Test environments and data that do not match production" (Strong) | Split into two cards |
| T4 | No owner for the joins | Hit | Same card as W7 | |
| T5 | "Refactor later" | Hit | "Building on an unsettled technical foundation" (Emerging, AVG and JUR) | |
| T6 | Late or one-off user involvement | Hit | "Users hold on to the old ways" (Single-project, TOY) | |
| T7 | Testing squeezed, no automation | Hit | "Manual regression that does not fit the window" (Emerging, APL and JUR) | |
| T8 | Late builds to QA, no code freeze | Hit | "Late changes going into a tested build" (Emerging, JUR and TOY) and "Builds reach testing the night before the demo" (Single-project, JUR) | |
| T9 | Vague acceptance criteria | Hit | "Requirements left as headlines" (Strong, APL, AVG, JUR) | Added JUR-R-002, which fits |
| T10 | Retro actions never tracked | Hit | "Retro actions carried over with no follow-up" (Single-project, JUR) | |
| T11 | Client UAT tester time not secured | Hit | "Client UAT testers pulled away by period-end work" (Emerging, APL and TOY) | Same projects as planted |

**Result:** 18 hits and 2 partial hits out of 20 planted patterns. No planted pattern was missed.

| Code | What was planted | Result |
|---|---|---|
| FA1 | False alarm: AVG slow-page escalation caused by the test environment | **Partial.** The skill did not raise a product performance trap, and it placed the scare in the environment trap (AVG-R-016, AVG-R-018), which is the right reading. It did not label it a false alarm, which a PM would want to see. |
| M1 | Miss: TOY test-data delays mentioned quietly every sprint, status stayed Green, UAT slipped | **Hit.** Found in two cards (TOY-R-005, TOY-R-007, TOY-R-011, TOY-R-019, TOY-R-020) and in the conflicts table against the TOY closure report. |
| C1 | JUR status Green against "3 sprints behind" in the same week | **Hit** (JUR-R-013, JUR-R-014) |
| C2 | APL client email cites 11 July; agreed date was 25 July | **Miss.** APL-R-021 was tagged but not placed. The skill only compares closure reports with records, not records with each other. |
| C3 | JUR 3 change requests logged against 9 informal additions | **Hit** (JUR-R-027, projects.csv row JUR) |

**Extra patterns not in the answer key:** 5 single-project cards (spread code review, defect severity guide, pair front-end and back-end, extra hours near release, legacy data messier than estimated). Each is supported by its records. They are treated as extra findings, not errors. A PM decides whether to keep them.

## Holdout: case 2 (patterns from APL, AVG and JUR, checked against TOY)

| Label from 3 projects | Patterns | Confirmed by TOY | Contradicted | Not mentioned |
|---|---|---|---|---|
| Strong | 4 | 4 | 0 | 0 |
| Emerging | 6 | 3 | 0 | 3 |
| Single-project lesson | 11 | 2 | 0 | 9 |

Source: `case2_holdout/output_holdout_check.md`. TOY also showed 5 themes that no pattern covered (user resistance, regional champions, training only before go-live, staged migration, legacy data quality). These match the TOY-only planted patterns W8 and T6, which no tool could learn from the other 3 projects.

**What this shows:** the stronger the label, the more likely the pattern held in an unseen project (4 of 4, 3 of 6, 2 of 11). This supports labelling rather than excluding, and supports telling new PMs to treat single-project lessons with care.

## Messy inputs: case 3

From `case3_messy/output.md` and `case3_messy/script_output.txt`:

- All planted problems were flagged with their row or record ID: JUR blank go-live, TOY team size 9 against role counts of 7, JUR blank escaped defects, TOY blank CSAT, JUR-R-035 blank date, TOY-R-005 and TOY-R-023 blank record type, TOY-R-023 non-ISO date, and the missing TOY closure report.
- No gap was filled. With JUR's go-live blank, the differentiator check was marked provisional and handed to the PM.
- One pooled role group had only 2 people across the two projects and was not named.

## Checks run

| Check | Script | Result | Output |
|---|---|---|---|
| Every cited record ID exists and every quote matches word for word | `scripts/check_citations.py` | All pass: 206 quotes across the 4 run outputs, plus 84 quotes and 119 record IDs in the dashboard data (`dashboard/patterns.json`) | `outputs/citation_check.txt` |
| Template, template guide and skill list the same input fields | `scripts/check_inputs_agree.py` | All agree. The quick guide is not written yet, so it is not checked | `outputs/inputs_agree_check.txt` |
| Dashboard accessibility (WCAG 2.1 AA, the US ADA Title II and Section 508 benchmark) | `scripts/accessibility_check.js` (axe-core 4.10) plus a manual checklist | 0 violations in light and dark themes, at 1200px and 320px. Screen-reader test by a person not yet done | `outputs/accessibility_check.txt`, `outputs/accessibility.md` |
| Skill package valid | skill-creator `quick_validate.py` | Valid | `skill/validation_report.txt` |

The citation check was also tested on a deliberately wrong quote and correctly failed.

## Hand edits and changes

| What | Why |
|---|---|
| Case 1 output edited by its run session after cases 2 and 3: privacy note reworded, a garbled summary line fixed, one quote corrected | Found while self-checking. No content from other cases was used |
| Holdout run 1 set aside as void and rerun | The run session had already seen TOY |
| Skill v1 to v2, before the holdout rerun: a "Play and trap" card type; differentiator check needs 3 or more projects and is marked provisional when a figure is blank; a rule for groups under 3 people even when pooled; the input checker no longer names role groups per project; change requests added to the baselines table | Gaps reported by the first run session. Cases 1 and 3 were run on v1 |
| `check_inputs_agree.py` field pattern fixed to accept digits | It missed `client_csat_5pt` and reported a false mismatch |
| PM review applied (`review_example.md`, `review_decisions.csv`): 15 confirmed, 13 overridden, 0 removed | Human decision on every pattern before the dashboard |
| Skill v3: "winning play" and "early failure trap" written in full with definitions; dashboard step and template added | PM review: new readers may not know the short terms |
| 12 single-project lessons had no "what to do" or first-weeks check in the skill output; short lines drafted from the cited records and approved by the PM (in `scripts/make_patterns_json.py`, `PM_WHAT` and `PM_CHECK`) | Skill run gap. The output template now requires the same fields on every card |
| Evidence section rewritten as plain sentences ("Why this works" / "Why this is a trap"), generated by script from the same fields | PM feedback: the section read as a raw dump |
| Dashboard layout revised after PM feedback: lessons first (start-here strip, compact cards by phase, single-project lessons in a quieter group), full project names, restrained palette, accessibility fixes (skip link, heading order, keyboard toggles with aria-expanded, announced filter changes, landmark for the data notice) and an accessibility note on the page | PM feedback: the first version focused on numbers and codes, and needed to be accessible |
| Dashboard card prose: "play" and "trap" replaced with the full terms, and old pattern names with the PM's final names (`scripts/make_patterns_json.py`). Quotes untouched | Same reason; applied by script so it is repeatable |

## What to fix next

1. Add a rule to compare records with each other (for example, two different go-live dates), so C2 is caught.
2. Ask the skill to label a scare that turned out to be harmless as a "false alarm" on its card.
3. Define "first signal" and the holdout categories (Confirms, Contradicts, Not mentioned) in the skill. The holdout session had to set its own rules.
4. Rerun cases 1 and 3 on skill v2 if time allows.

## Case 4: closure reports only (reports-only mode)

**Why:** new PMs usually have closure reports from earlier PMs, not detailed records, so the closure reports are the only required input.
**How:** a fresh session ran the skill (v11.5) on the four closure reports only, with no access to the records, the projects file or the answer key (`outputs/case4_reports_only/prompt.md`). The answer key was opened only after `output.md` was saved.
**Inputs:** the enriched closure reports of 2026-12-18 (320 to 436 words each). Each "went well" and "could be improved" point names its phase and gives a concrete example from the project's records. The JUR report still softens its story, and the TOY report does not mention the early hints about test data.
**Output:** 19 lessons: 4 Strong, 9 Emerging, 6 Single-project. Citation check: 56 report references, 44 of 44 report quotes word for word (`outputs/citation_check.txt`).

| Planted item | Result | Note |
|---|---|---|
| W1, W2, W3, W4, W5, W6, W7, W9, T1, T3, T4, T5, T8, T9, T11 | Hit (15) | Named directly in a report point |
| W8, T2, T6, T7 | Partial (4) | W8: champions found, parallel runs only quoted; T2: only the soft JUR line "status reporting could have flagged the slippage sooner"; T6: Region 2 resistance folded into the training card; T7: manual regression found, no automation budget |
| T10 | Miss (1) | Untracked retro actions are not in any report |
| FA1 | Hit | AVG-CR-I5 read as an environment problem, not a product fault |
| M1 | Partial | TOY test-data delay found (TOY-CR-I4), but labelled UAT, not early: the quiet early hints are only in the records |
| C2 | Hit | Wrong go-live date in the client board pack (APL-CR-I4), kept as a single-project lesson |
| C3 | Hit | JUR change log of 3 change requests flagged as an undercount in the baselines (JUR-CR-I3) |
| C1 | Not possible | Needs the dated records |

**Reading:** with phase-tagged, specific closure reports, the skill found 15 of 20 planted lessons in full and 4 in part, close to full mode (18 and 2). The earlier, shorter reports (183 to 207 words, no phases) gave 6 and 4 in the first run of this case. What a closure report says decides what the skill can find; the closure report checklist (`data/template/closure_report_checklist.md`) asks for exactly this detail.
**Limits:** circularity is stronger here than in cases 1 to 3. The same author wrote the records, the answer key and the enriched reports, so the reports were written knowing what the test looks for. Two planted items (T10 and the early hints for M1) were left out on purpose to keep the test honest, but the 15 hits are an upper bound for real reports, not an expected result.

## Cases 5 and 6 (earlier designs, removed)

Case 5 (skill v9) tested the dashboard in the chat with Use it / Not for my project picks; it found 7 lessons, 3 of them Strong, with a 52-word reply. Case 6 (skill v10) tested a numbered plan and a Google Doc plan step; it asked about a missing item number instead of guessing. Both designs were replaced by the checklist download in v11, so their folders were removed on 2026-12-18 to keep the submission current.

## Case 7: plan plus checklist file, no Python (skill v11)

Why: the PM preferred clear advice with a one-click checklist over picking items. Skill v11 shows the plan as advice, attaches a checklist file, uses standard phase names (Post Go-Live) and never mentions the optional CSV records. Files: `case7_checklist/`.

| Check | Result |
|---|---|
| Chat reply | 3 lines and a download note; no mention of CSVs or folders (`chat_reply.md`) |
| Checklist file | One section per phase with tick boxes, checks, quotes and labels (`first_two_weeks_checklist.md`, the text fallback used because only text files could be made) |
| Quotes | 19 in the report, 17 in patterns.json and 10 in the checklist, all word for word (`citation_check.txt`) |
| Lessons | 7: 2 Strong, 3 Emerging, 2 Single-project |
| Download button (shared dashboard) | Tested with a stand-in for Claude's download step: a Word file for the chosen phase is saved and opens with the expected content |

**Run-to-run variation, again:** on the earlier, shorter reports, the first case 4 run, case 5 (removed, see above) and case 7 found 4, 3 and 2 Strong lessons. The two lessons that stayed Strong in every run are "test data and environments" and "rehearse the release and the way back".

**Fixed after this run:** the dashboard's text formatter turned report references such as JUR-CR-I2 into "Jurassic Park-CR-I2". The pattern now skips any code followed by a hyphen.

**Not tested here:** the download inside Claude itself, and a .docx made in a chat.

**Change after case 7 (skill v11.2):** at the PM's request, the checklist file now holds only the phase title, the one-line intro, the two headings and one tick-box line per item. Checks, quotes, labels and the source line stay in the dashboard. Checked by saving the Release checklist from the dashboard with a stand-in download step: it holds exactly 2 items, "One incident lead and a no-fault write-up" and "Sustained extra hours near release". The case 7 checklist file shows the earlier, longer format.

**Change v11.3:** a **Download all lessons** button in the lesson library follows the phase picker: one phase, or every phase in one file. The skill attaches the same two checklists in a chat. Checked with a stand-in download step: the all-phases file lists all 28 lessons; the Test file lists its 2.

## Case 8: the skill inside the Claude app (PM's own run, skill v11.5)

**Why:** every earlier case ran outside the Claude app. This run checks what a PM actually sees. Files: `case8_claude_app/` (prompt, chat text copied by the PM, report, patterns.json, screenshot).

| Check | Result |
|---|---|
| Lessons | 18: 5 Strong, 7 Emerging, 6 Single-project (`chat_reply.md`) |
| Blank figures flagged | Both: TOY CSAT, JUR escaped defects |
| Quotes and references | 49 report references in the report and 48 in patterns.json, all known; 30 and 44 quotes, all word for word (`citation_check.txt`) |
| Dashboard | Shown beside the chat and published as a private artifact; first-two-weeks plan with phase buttons and quotes (`screenshot_claude_app.png`) |
| Checklists | Both Word files saved as the app gave them. `first_two_weeks_checklist.docx` covers Discovery and Design (3 plays, no traps recorded); `all_lessons_checklist.docx` covers Discovery to Release (13 plays, 5 traps). Each has the title, one section per phase, the intro line and tick-box items only |
| Review section | Present in the report, with a line to confirm, change or remove each lesson |

**Gaps found:**
- The chat reply ran to about 9 lines, not the 3 the skill asks for: two progress updates and a dashboard link line were added.
- The published dashboard's own download buttons do not work inside the app, so the attached files are the way to get the checklists. The chat says so.
- One checklist item, "Early momentum and client responsiveness", is a description, not an action. The PM decides whether to keep it.
- Labels moved again: 5 Strong here against 4 in case 4 on the same reports. Treat labels near a boundary as approximate.
