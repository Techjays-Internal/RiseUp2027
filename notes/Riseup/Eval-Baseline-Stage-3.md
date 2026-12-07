---
tags:
  - rise-up-2027
  - standup-copilot
  - evals
created: 2026-12-01
updated: 2026-12-01
---

# Eval Baseline (Stage 3)

> Back to [[Rise-Up-2027-Index|Rise Up 2027 Index]] · Project: [[Standup-Copilot-Project-Plan|Standup Copilot]] · Log: [[Work-Log|Work Log]]

13 synthetic, hand-labelled cases in `evals/cases/` (product "Larkspur", meeting date 2026-12-01). The labels were committed before any model run. Run with `python -m standup_copilot eval --engine raw|langgraph`.

## Cases and tricks
| Case | Trick |
|---|---|
| c01 | happy path (port of ex01) |
| c02 | unclear owners → `unknown` |
| c03 | vague dates → `unknown`; "by Thursday" |
| c04 | seeded blocker → `resolved` |
| c05 | seeded action → `update`, due moved; plus a risk |
| c06 | decision vs action ("we'll go with Postgres" / "Leo will migrate") |
| c07 | nothing actionable → empty list |
| c08 | explicit dates with punctuation ("by Dec 10.", "Thursday,") |
| c09 | "I'll take it" → speaker; "someone from QA" → `unknown` |
| c10 | seeded blocker still open → `update`, not new |
| c11 | two similar blockers, only one resolved (wrong-id trap) |
| c12 | conditional risk + mitigation action |
| c13 | long standup, owner reassigned → `update` with new owner |

## Baseline (one run per engine)
| Engine | Pass | Fail | Error | Failing case |
|---|---|---|---|---|
| raw | 12/13 | 1 | 0 | c09 — the QA re-test was typed `blocker` |
| langgraph | 12/13 | 1 | 0 | c02 — both orphaned tasks were typed `blocker` |

**The only failure pattern:** an unowned task is typed as a `blocker` instead of an `action`. The owner correctly stays `unknown`. No guessed owners or dates, no wrong tracker ids, no run errors. Every seeded reconcile trick passed on both engines.

**Takeaway:** the engines are tied, and the suite is close to saturated. To show an improvement in Week 2/3, add harder cases or repeat runs. Candidate prompt fix: "unowned work is an action with owner unknown, not a blocker".

Full tables and reasoning: `DECISIONS.md` § "Stage 3 — eval baseline".

## After the fix (Stage 4, Task 7)
The prompt fix (unowned work is still an `action` with owner `unknown`) took both engines to **13/13 on two full runs each**, no regressions, 0 extras. Before/after table: `DECISIONS.md` § "Stage 4 — fix the worst failure, re-run". Summary in [[Week-1-Write-up|Week 1 Write-up]].
