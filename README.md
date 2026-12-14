# Winning plays and early failure traps

A Claude skill that reads the closure reports a new PM already has and turns them into a dashboard. The dashboard opens with a plan for the PM's first two weeks: winning plays to put in the plan and early failure traps to watch for, each with a quick check and an evidence label.

> **Synthetic data:** the four projects (Apollo 13, Avengers, Jurassic Park, Toy Story) are invented and shown as an illustration, not evidence.

- **Write-up:** [Rise Up write-up](https://claude.ai/artifact/P1TgxjKEAhBg5FcT9tpCH3)
- **Dashboard:** [Winning plays and early failure traps](https://claude.ai/artifact/3z7UzH1xQ1xafM4f97RT6b), also saved as `outputs/dashboard/dashboard.html`
- **Start here:** `docs/quick_guide.md` (install, inputs, ground rules)

## The problem

| | |
|---|---|
| User | New PMs joining the company |
| Inputs | Closure reports from previous PMs |
| Output | A first-two-weeks plan for the project's phase, backed by a library of lessons with source references, evidence labels and PM decisions |
| Why it matters | New PMs ramp up faster with proven practices and lessons from their peers and teams |
| Out of scope | Live project tracking, cost or schedule estimates, staffing decisions, real client data |

**What Claude does:** checks the inputs, finds and labels lessons, quotes its sources. **What the PM decides:** which checklist items to act on, and how.

## Folder layout

| Folder | Contents |
|---|---|
| `docs/` | `quick_guide.md`: one-page setup, install, inputs and ground rules. The write-up is the Claude Doc linked above |
| `skill/` | `plays-and-traps.zip` (install this), the unzipped skill folder, `validation_report.txt` |
| `scripts/` | Checks run on the outputs: `check_citations.py`, `check_inputs_agree.py`, `accessibility_check.js`; `make_patterns_json.py` builds the dashboard data |
| `data/` | Synthetic closure reports; synthetic project records, used only as test data for the evaluation; their generator and validator, the answer key (opened only after test runs), `template/closure_report_checklist.md` |
| `outputs/` | Six test runs with exact prompts and full outputs, `evaluation.md`, the filled PM review, check results, the dashboard |

## Rubric map

| Area | Where it is shown |
|---|---|
| Problem | This README (table above); write-up, What I tried; `skill/plays-and-traps/SKILL.md` |
| Works | `outputs/case1_full_blind/`, `case2_holdout/`, `case3_messy/`, `case4_reports_only/`, `case7_checklist/`, `case8_claude_app/` (the PM's own run in the Claude app): prompts, script output and full skill output |
| Accuracy | `outputs/citation_check.txt` (every quote and ID checked against its source), `outputs/*/script_output.txt` (baselines with source rows) |
| Judgment | `outputs/review_example.md` and `review_decisions.csv` (28 lessons: 15 confirmed, 13 overridden, 0 removed); each PM decides which checklist items to act on |
| Evidence | `outputs/evaluation.md`: blind test, held-out project, messy inputs, reports only; hits, misses, hand edits and circularity |
| Reuse | `skill/plays-and-traps.zip` + `validation_report.txt`, `docs/quick_guide.md`, `data/template/closure_report_checklist.md`, `outputs/inputs_agree_check.txt` |

## Re-running the checks

Every script has been run and its output committed, so nothing needs to be run to review. Python 3.8+ is needed only to re-run the checks yourself, not to use the skill: the skill does the same checks by reading the files when Python is not available.

| Script | Runtime | Command (from the submission folder) |
|---|---|---|
| `check_reports.py`, `check_inputs.py`, `baselines.py` (in the skill) | Python 3.8+, standard library | `python3 skill/plays-and-traps/scripts/check_reports.py data/closure_reports/*.md` |
| `check_citations.py` | Python 3.8+, standard library | `python3 scripts/check_citations.py data/synthetic_records.csv data/synthetic_projects.csv --reports data/closure_reports outputs/case*/output*.md outputs/dashboard/patterns.json`; case 7 uses `--reports outputs/case7_checklist/inputs` (the earlier, shorter reports) |
| `check_inputs_agree.py` | Python 3.8+, standard library | `cd scripts && python3 check_inputs_agree.py ..` |
| `accessibility_check.js` | Node 18+, puppeteer-core 22, axe-core 4.10, Chrome | `node scripts/accessibility_check.js outputs/dashboard/dashboard.html /path/to/chrome` |

## Limits

- Synthetic data: the results show the method works, not that the lessons are true.
- Circularity: Claude wrote the data, the answer key and the skill. Fresh sessions, rules frozen before testing and the answer key opened last reduce this; they do not remove it.
- The automated accessibility scan found no issues (WCAG 2.1 AA); a screen-reader test by a person has not been done.
