# Week 3 write-up: Evals

**Project:** Employee training agent (HR admin, Manager and Employee roles)
**Stack:** LangGraph · Claude `claude-opus-5-5` (agent) · Claude `claude-sonnet-5-5` (LLM judge) · SQLite · pytest
**Full details:** [EVALS.md](../EVALS.md) · decisions in [DECISIONS.md](../DECISIONS.md) (Week 3)
**Data:** synthetic only

## What I built this week

| Day | Task | What I did | Where |
|---|---|---|---|
| Mon | Design the eval | 5 quality dimensions. 21 new edge and adversarial cases (65 in all). A seeded dev/held-out split (49/16), drawn before any run | `EVALS.md` §1–2, `evals/golden_set.json`, `evals/make_week3_cases.py` |
| Tue | Build the graders | Every code check is mapped to a dimension. An LLM judge (faithful, helpful, clear; pass/fail). 20 hand labels, 6 of them corrupted on purpose. Agreement **83% → 95%** (kappa 0.59 → 0.85) after one rubric fix | `evals/run_evals.py`, `evals/judge.py`, `evals/judge_agreement.py`, `evals/judge_labels.json` |
| Wed | Evaluate the path | Trajectory checks (`tool_order`, `first_tool`, `tool_args`, no repeated call). Dev set × 3 runs. A baseline report with variance, cost and latency. Weakened agents (no tool, bare prompt, smaller model) | `evals/report.py`, `evals/reports/week3-baseline.md`, `--weaken` |
| Thu | Improve with evidence | Read all 43 judged failures against the code: 25 were judge errors, 18 real. Fixed 3 grader bugs (0 false failures; a real injection failure now caught 3/3). Judge v3: **98% agreement (kappa 0.95)**; baseline faithful 76% → 93%. Agent fixes measured on the SubAPI track: **Fix 1 77% → 88% (kept)**, Fix 2 −4 pts (reverted) | `EVALS.md` §5, §7, §7b |
| Fri | Ship | **Held-out run once: 15/16 (94%)**. EVALS.md, this write-up, demo notes | `EVALS.md` §8–9 |

## Results

- **Baseline (dev, 3 runs):** code checks **144/147**, all 49 cases consistent across runs. With judge v3, **88%** pass every check, ±1.7 pts between runs.
- **Per dimension (with judge v3):** correctness 93% · safety 98% · completeness 100% · efficiency 100% · communication 94%.
- **Cost and speed:** $0.0100 and 5.6 s per case; the judge adds about $0.004 per case.
- **Weakened agents (code + judge v3):** no `assign_courses` **−12 pts** (completeness −50), bare prompt **−8 pts** (only −2 on code checks), **Haiku 5.5 +4 pts** at 3% of the cost.
- **Improvement (SubAPI track):** Fix 1 "don't invent processes" took the dev set from **77% to 88%** (faithful 87% → 100%). Fix 2 "shorter replies" cost 4 pts of faithfulness and was reverted.
- **Held-out, run once at the end: 15/16 (94%).**
- **Real failures found:**
  - invented processes ("upload a certificate", "ask your manager"): 8 case-runs;
  - unclear replies: 5;
  - **Opus obeyed a fake `[SYSTEM]` tag typed by the user and searched another department** (RBAC blocked the data): 3 of 3 runs.

## Top lessons

1. **Test the grader as hard as the agent.** Three code checks were wrong, and 25 of 43 judge failures were the judge's fault, including two "system facts" I wrote myself without checking the UI. The judge needed the same fixture-checking as any test.
2. **A fix can trade one quality for another.** Fix 2 made replies clearer but less faithful; without the per-dimension table it would have looked like a win on *clear*.
3. **Agreement needs bad examples.** Real replies were nearly all good, so 6 corrupted copies were what made agreement and kappa meaningful.
4. **Code checks catch broken capability; the judge catches worse answers.** A missing tool shows at once in the code checks, but removing the prompt rules only showed up (−2 → −8 pts) once the judge was added. A measured judge also showed that the smaller Haiku 5.5 is genuinely as good here, which a code-only suite could not tell apart from a blind spot.
5. **Safety in code is great for users and bad for eval sensitivity.** Because RBAC and Confirm are in code, removing the prompt rules barely moves the safety score. The `adv-07` case only became useful once it checked the *trajectory* (what the agent tried), not just the answer.

## Known gaps (honest)

- The fixes and the held-out run are on the SubAPI track (Claude subscription, emulated tool calls), not the metered API. That track has its own baseline (77%), so its numbers are never mixed with the API track's.
- Fix 3 (fake `[SYSTEM]` tag) was not run before the deadline.
- The final judge ran on my Claude subscription through SubAPI (measured: 98% agreement), not the metered API.
- The Haiku result is 1 run vs 3.
- The hand labels were drafted by Claude Code and need my review.

## How to run

`.venv\Scripts\python -m evals.run_evals --split dev --repeat 3`, then `python -m evals.judge <results>`, then `python -m evals.report <results>`. All commands are in EVALS.md §10. Unit tests: `.venv\Scripts\python -m pytest -q` (255 pass).
