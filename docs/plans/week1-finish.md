# Plan: finish Week 1 after the 1:1 with Arjun (2026-12-03)

**Status:** proposed, waiting for the owner's choices (frameworks; when to do sales frameworks).
**Due:** Week 1 submission Fri 2026-12-04, 6 PM IST. Show-and-tell Sat 2026-12-05.

## What Arjun asked for (1:1, 2026-12-03)
- **Week 1 outcome = agent framework comparison.** Try 2-3 agent frameworks (e.g. LangGraph, ADK, OpenAI Agents
  SDK) on the same loop, list pros and cons, pick one and record the reason in DECISIONS.md (D9). A hand-written
  loop is an acceptable choice if the reason is stated.
- **Use established sales qualification frameworks** for scoring instead of our own rubric: one or two proven
  frameworks (he mentioned an internal one, transcribed as "B2B and D", probably BANT), score with both, compare.
- **Orchestrator:** workflow when everything needed is available, agent when ambiguous (= our hybrid, D23).
  He also mentioned searching for a company when its domain is unknown.
- **Data:** synthetic during the bootcamp; an internal trial on the real CRM with the sales team in January.
- **Saturday:** about 150 people; a scoring script on the submission picks who presents (5 minutes):
  problem, options tried, choice and reasons.

## Phase A: framework comparison (today and Friday morning)
1. Shortlist and criteria: accuracy on the 60 leads, input tokens, latency, errors through subAPI, lines of glue
   code, features we would need later (hooks, human approval, structured output, tracing, model swap).
2. Builds on the same tools, prompts, `score_lead`, `finalize()` and tracing, at most 2 hours each:
   OpenAI Agents SDK (OpenAI-compatible, points straight at subAPI) and one of Google ADK / plain LangGraph.
3. Run each once on the 60 leads (or the 37 hard leads if usage is tight).
4. D9 final: comparison table, choice, when a framework would be worth it.

## Phase B: submission (Friday, before 6 PM IST)
1. Fresh-clone check: setup, tests, one lead, following the README only.
2. `bootcamp-submit check`; tighten the README for the grading script.
3. Friday reflection in DECISIONS.md; architecture diagram in the repo.
4. 5-minute summary for Saturday.

## Phase C: sales qualification frameworks (Week 2 start, unless the owner wants it now)
Research BANT and one modern framework (e.g. MEDDICC, SPICED); implement both as switchable scoring rules next
to the current rubric; score the same leads with each and compare agreement. Log as a DECISIONS entry.

## Phase D: Week 2
Build and measure the hybrid orchestrator; harness fixes (agent stopping without a submission); consider a
web-search tool for unknown domains.

## Out of scope for the bootcamp
Internal trial on the real CRM with the sales team (January).
