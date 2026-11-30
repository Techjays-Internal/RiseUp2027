---
name: rise-up
description: The Rise Up 2027 Engineering bootcamp rules, weekly plan, deliverables and Friday submission for this project (week 1 frameworks, week 2 harness, week 3 evals). Use when planning the week's work, checking what a week requires, preparing the Saturday write-up, or submitting with bootcamp-submit.
---

# Rise Up 2027: Engineering track

Three weeks in December 2026: about an hour a day, Saturday show and tell (Dec 5, 12, 19, full day,
online). Individual work. One project carried across the three weeks. POCs: Shun and Arjun.
Program FAQ: https://docs.google.com/document/d/1OL_Qz36lEpDnEijwNYMw0-k3evY5IfZvTiHN_vXAtGY

## Rules
- Synthetic or public data only. Never customer or client data, names or secrets, in code, write-up or repo.
- Any framework or none; the choice is explained in `DECISIONS.md`. Open source preferred.
- Paid API keys or subscriptions: ask Arjun first (case by case, hard cap). Don't sign up for paid
  services yourself.
- Code reaches the bootcamp repo only through `bootcamp-submit`; manual pushes are disabled.

## Every week the repo must have
- `README.md`: problem, setup, how to run the agent, how to run the evals.
- `DECISIONS.md`: dated choices with reasons, plus the week's reflection.
- A step-by-step trace for every run: model calls, tool calls, results, tokens, latency.
- Keys in `.env` only (the evaluator copies `.env` into its working copy).

## Weekly plan

**Week 1, frameworks** (Dec 1-4): a working end-to-end agent on a framework chosen for stated
reasons, and a first golden set of 10-15 cases with a pass/fail runner. Raw loop by hand first, then
the framework. Done: LangGraph agent, raw loop, 15 cases.

**Week 2, harness** (Dec 7-11): the agent survives the real world.
- Mon: show and tell; review the week 1 score and feedback (`bootcamp-submit status`); run the golden
  set and sort failures (wrong tool, bad arguments, gave up early, looped, hallucinated); per-step
  tokens, latency and cost in the trace.
- Tue: validate tool inputs against a schema; timeouts and retries with backoff on external calls;
  errors the model can act on; test a killed tool, malformed data, an empty result.
- Wed: what goes in the system prompt vs fetched on demand; truncate or summarise old steps on long
  runs; persist state if needed; loop detection (same tool, same arguments).
- Thu: per-run cap on steps and cost with a clean stop; confirmation for any write, send or delete;
  treat tool output as untrusted (one prompt-injection test through a tool result); grow to 25+ cases.
- Fri: harness diagram in README; average cost and latency per run over the golden set; decisions logged.

**Week 3, evals** (Dec 14-18): show with numbers how good the agent is and how much it improved.
- Mon: 3-5 quality dimensions; 50+ cases incl. edge and adversarial; dev / held-out split.
- Tue: code-based graders where possible; LLM-as-judge with a rubric for the rest; hand-label 15-20
  cases and measure judge agreement.
- Wed: trajectory checks (right tools, sensible order, no wasted steps); 3 runs each for variance;
  baseline report; deliberately weaken the agent (smaller model, disabled tool) and confirm scores drop.
- Thu: fix the 2 biggest failure categories, one change at a time, before/after table, regression check.
- Fri: run the held-out set once; `EVALS.md` (what and why, baseline vs final, known gaps); a 10-minute demo.

What is looked for: week 1 a clear problem, a reasoned framework choice, an agent that works end to
end; week 2 robustness, observability, cost awareness; week 3 evals that measure what matters and
evidence of improvement. A lead's review of the repo and decision log weighs as much as the score.

## Friday submission

The playbook says run it by **6 PM IST**; the server shows the actual close time
(`bootcamp-submit check`), which in week 1 was Saturday 00:29 +06 (23:59 IST).

1. Run the `verify` skill (Poetry commands), including the fresh-clone check.
2. The user runs, in the project folder: `bootcamp-submit`, confirms their GitHub username, picks the
   Engineering stream, checks the summary (files counted, `.env` excluded) and answers `y`. **One
   submission a week, final.** Claude does not run the submit itself; it prepares and verifies.
3. If interrupted: `bootcamp-submit rescore`. Problems: `bootcamp-submit --debug`, output to a facilitator.
4. Write-up: a copy of the template
   (https://docs.google.com/document/d/16haKMvm9mnYFfTFv79PiOvDkwO1DMGZ6V6GtJ0SdviE/copy) with
   What I tried / What worked (and the eval that shows it) / What I'd reuse / What I'd warn others
   about / Repo / What I'll demo, sent through the form
   (https://docs.google.com/forms/d/e/1FAIpQLSdo2I3FlkUhNTxbYNmjjSi5ll2tJb_1CZR2IOBwqsm1Ta8aJA/viewform)
   by Friday. Same template and form every week.

## Local material
`.local/riseup-2027/` (gitignored, never submitted) holds the playbook (`RiseUp 2027.docx`) and the
`bootcamp-submit` download. The playbook's evaluator column is for facilitators; don't copy it into
the repo or the write-up.
