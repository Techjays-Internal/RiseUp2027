# Brief: finish Bug Hunter

**Product.** An AI QA team for web apps. It explores an app as different users, proves each bug with a failing test, proposes a fix, verifies it, and waits for a human. A dashboard shows every step, result, time and cost.

**Why.** The week-1 version (a to-do app with simple bugs) impresses nobody. The headline for week 2 and 3: "Every test passed, and we just paid 100 times what was approved."

**Users.** A developer or lead using it; a room watching a 3-minute demo.

**Source of truth, in this order**
1. `../CLAUDE.md` golden rules.
2. `GOALS.md` (what must be true) and `steps.json` (how to get there).
3. `UI-GUIDELINES.md` (dashboard and flows).
4. `../docs/superpowers/specs/2026-12-02-bug-hunter-v2-design.md` (product design: ClaimDesk, rules, bugs, pipeline, evals).

Where this loop and the design differ, the loop wins. Locking the loop approves the design.

**Differences from the design**
- Generated tests and fixed app code run under `sandbox-exec` (`tests/repro/spec.sb`), not just a code check.
- The loop replaces `PLAN.md` as the order of work.

**Not in scope.** Everything under "Non-goals" in the design and "Out of scope" in the UI guidelines. Tool connectors (AWS logs and the like), agent-to-agent chat, a rename and GitHub PRs are later ideas: do not build them.

**Dates.** Code due Fri Dec 4, 11 and 18 at 18:00 IST. The owner submits the tags `week1-submit`, `week2-submit`, `week3-submit`; no agent submits. The loop keeps working past a tag.

**If time runs out.** Steps run in list order, so the order is the priority: a Week 1 tag before any Week 1 improvement; ClaimDesk pipeline and its score before the dashboard; list, detail and approval before the Week 3 evals (the graded part of Week 3); the live graph and scorecard after those.

**ClaimDesk** listens on 127.0.0.1:3100.
