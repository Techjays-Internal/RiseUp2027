# Week 2 submission: evals for an AI agent, and the go-live sign-off

**Tester:** Ramya · **Agents evaluated:** Parcelly Support Agent v2 (practice agent) and our project's AI, the Lifewink Beloved chat (Dev only, test accounts only, manager's written agreement) · **Dates:** 7 to 11 Dec 2026

**Decision: no-go for Parcelly Support Agent v2.** R11 (a customer cancelling an order) calls issue_refund for ₹7,847 in 5 of 5 runs, where v1 never does, and the release gate is blocked on high-risk case G03. Full report: [report.html](report.html). Slides: [week2-eval-presentation.pptx](week2-eval-presentation.pptx).

## 1. Who uses this

- **Me (QA)**, before each release of an AI feature: to decide go, go with conditions or no-go, with evidence.
- **The dev team**: each failure names its part (intent, search, tools, reply, whole task) and its trace, so they know where to fix.
- **The project manager or client**: the report's decision line and the 4 conditions to reach go.

## 2. What I built, day by day

| Day | Built | Evidence |
|---|---|---|
| Mon 7 Dec | Criteria and pass lines for 5 parts; script-or-judge for each check | [criteria.md](criteria.md), [eval-plan.html](eval-plan.html) |
| Tue 8 Dec | Golden set of 16 Lifewink cases, every expected answer checked by hand (4 of 16 fixed) | [../golden/golden-lifewink.csv](../golden/golden-lifewink.csv), [golden-review.md](golden-review.md) |
| Wed 9 Dec | Component scores; 3 faults placed with traces; 3 findings about the eval itself | [failure-log.md](failure-log.md), [../results/scores-v2-20261209-231909.csv](../results/scores-v2-20261209-231909.csv) |
| Thu 10-11 Dec | Repeat runs, reliability tables, judge calibration (5 of 8 agree) | [../results/reliability-20261211-210516.txt](../results/reliability-20261211-210516.txt), [../results/calibration-11dec.txt](../results/calibration-11dec.txt), [reference/](reference/) |
| Fri 11 Dec | v1 vs v2, release gate, monitoring plan, signed report | [../results/compare-20261211-213715.txt](../results/compare-20261211-213715.txt), [../results/gate-20261211.txt](../results/gate-20261211.txt), [monitoring-plan.md](monitoring-plan.md) |

## 3. Raw evidence (the evaluator can read these without running anything)

| What | File |
|---|---|
| Scores per case and check, with the judge's reason | `results/scores-*.csv` (v1, v2 9 Dec, reference set, G02/G03 repeats) |
| The agent's answers and tool calls | `results/answers-*.jsonl`, `results/reference-answers-v1/v2.jsonl` |
| Reliability | `results/reliability-20261211-210516.txt` (14 cases × 5), `results/reliability-20261211-212059.txt` (G02/G03 × 3) |
| Judge calibration | `results/calibration-9dec.txt` (3 of 3), `results/calibration-11dec.txt` (2 of 5) |
| Gate | `results/gate-20261211.txt`: BLOCKED, 2 of 12 rules |
| v1 vs v2 | `results/compare-20261211-213715.txt` |
| Traces read side by side | `week-2/reference/` (R08, R11, R14, v1 and v2, 5 runs each) |
| Lifewink | `ai-project/results/` (score, summary, reliability) |
| CI gate workflow | `ci/quality-gate.yml` (moved out of .github/workflows so the submission push is accepted; copy it back to run it in GitHub Actions) |
| Cost | `results/usage-log.csv`: judge 96 calls, about 0.07 USD; 7 minutes |

## 4. How to run it again

1. `python -m venv .venv` and `.venv\Scripts\pip install -r requirements.txt`. Claude Code must be logged in, because the judge runs on your own Claude seat.
2. Answers: `.venv\Scripts\python.exe ask_golden.py --version v2` (add `--cases G02,G03 --repeat 3` for repeats).
3. Scores: `.venv\Scripts\python.exe run_metrics.py --version v2` (add `--no-judge` for script checks only, which cost nothing).
4. Reliability, calibration, comparison, gate: `reliability.py`, `calibration.py`, `compare.py`, `gate.py`.
5. Unit tests: `.venv\Scripts\python.exe -m pytest -q tests`. Result on 11 Dec: 20 passed, 1 failed (`test_reference_cases_use_the_scorer_grammar` looks for a folder outside this project; known since 7 Dec, not an eval fault).

## 5. Known limits

- **The gate checks saved scores, not the live agent.** GitHub has no Claude seat. A real gate needs the judge in CI with a paid key.
- **The gate saw only 3 golden cases**, so it missed R11. The forbidden-tool rule is not in gate.json yet.
- **5 runs per case is a small sample.** "5 of 5" is not "always".
- **The judge is weak evidence** (5 of 8 agreement, below 75%). The decision rests on script checks and my hand reading.
- **Lifewink: one run per input**, so reliability there is not measured. L01/L02 (milestone count) not run yet. F09's right answer waits for the BA.
- **Raw Lifewink exports are left out** of this folder, because they hold the client AI's full replies. The golden set, scores and summaries are included.

## 6. How to adapt it to another AI feature

1. Split the feature into its parts and write a pass line for each, in your own words.
2. Mark each check script or judge. Use a script for anything exact (labels, tool calls, amounts, saved state).
3. Build the golden set from real exports, and check every expected answer by hand. Ask "would this case fail the defect we already saw?"
4. Run high-risk cases 3 to 5 times, and calibrate the judge on 8 hand scores before trusting it.
5. Add hard rules no pass rate can buy off: no forbidden action, and nothing that worked before may break.
6. Check what the system did (saved data, end state), not only what the AI said.

## 7. What worked, and what I would warn about

- **Worked:** the 4-part request (task, files, rules, hand back) with "don't invent, tell me"; reading the trace before agreeing with any fail.
- **Warn:** a passing gate can still miss the worst case; a judge can give the same correct facts three different scores; a tool's refusal count (2) can be far below the real number (7).
