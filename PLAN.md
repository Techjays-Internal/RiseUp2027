# Rise Up 2027 — LLM Spend Auditor Agent: 3-Week Plan

Project approved by Arjun on 2026-12-02 ("sounds good").
Radar blip: **Token-cost engineering / Model routing (LiteLLM)**.

Key dates
- Fri Dec 4 / 11 / 18: write-up form + `bootcamp-submit` by **6 PM IST**
- Sat Dec 5 / 12 / 19: show and tell (full day, online)
- Rules: synthetic data only; keys in `.env`, never in code

---

## Week 1 — Frameworks (Dec 2–4)

Goal: a working end-to-end agent on a framework chosen for stated reasons, plus 10–15 eval cases.

### Wed — Foundation + raw loop
- [x] Repo setup: README.md, DECISIONS.md, .env.example, .gitignore
- [x] README: problem statement, why an agent, 5 example inputs
- [x] Synthetic data generator (`data/generate.py`) + fictional pricing
- [x] subAPI running in WSL (`npm run doctor` green, `npm start`); Python client verified
- [x] Raw agent loop, no framework: model call → tool call → result → repeat, `max_steps`
- [x] DECISIONS.md: what was tedious to hand-roll

### Thu — Framework + evals
- [x] Shortlist 3 frameworks (LangGraph, PydanticAI, OpenAI Agents SDK); spike top 2 (≤2 h each)
      — LangGraph blocked by Windows Smart App Control (uuid_utils DLL)
- [x] Pick one, log the decision in DECISIONS.md — PydanticAI
- [x] Rebuild in the framework with 5 tools (`src/agent.py`)
- [x] Step-by-step trace for every run (model calls, tool calls, tokens, latency)
- [x] 15 eval cases + pass/fail runner (`evals/`)
- [ ] Office-hours slot (optional — scope already confirmed by Arjun)

### Fri — Ship
- [x] Fix worst failures from own eval run — parallel confirmation prompts (lock + crash trace)
- [x] README: architecture sketch, how to run agent + evals; test from a fresh clone (passed 2026-12-04)
- [x] DECISIONS.md reflection: what the framework made easy / got in the way of
- [x] `bootcamp-submit` (from WSL; Windows installer blocked by Smart App Control) — **96/100**, 2026-12-04
- [x] Write-up template + form (submitted 2026-12-04)

---

## Week 2 — Harness (Dec 7–11)

Week 1 evaluator feedback (96/100) to fold in:
- [x] golden set (14/15): add failure-derived cases (parallel-confirmation bug) and cases hard enough
      that a weakened agent fails
- [x] trace (9/10): measure per-tool latency instead of `null`
- [x] runs-e2e (19/20): README one-line gateway check / smoke test (`curl .../v1/models`)
- [x] problem (9/10): add an ambiguous example (overlapping waste on one feature, vague question)

Goal: the agent survives the real world — tools fail gracefully, context stays under control,
risky actions are guarded, every run is observable and costed.

Rule for the week: one harness change at a time, golden set re-run after each, result logged in
DECISIONS.md with before/after numbers.

- **Mon — find where it breaks (baseline)**
  - [x] Quick wins from feedback: README gateway check + smoke test; ambiguous example in README
  - [x] Trace: measure per-tool latency (time each tool call), add per-run cost in USD
  - [x] Break it on purpose, record what happens: gateway down, tool raises, empty log file,
        malformed JSONL row, unknown feature name. Categorise: wrong tool / bad args / gave up /
        looped / hallucinated / crashed
- **Tue — harden tools**
  - [x] Input validation with clear, actionable errors (feature list, valid waste types)
  - [x] Gateway errors: retry with backoff on 5xx/timeout (seen: subAPI `502 invalid_provider_output`)
  - [x] Malformed or missing data handled without crashing; tests for each — break_it: 5 crashes → 0
- **Wed — context & state**
  - [x] Cap large tool results (e.g. top-N + summary) so a 50k+ row log doesn't flood the context
  - [x] Test on a 50k-row generated dataset; record tokens/latency vs 6.7k rows — "audit all": 151.6k → 21.5k tokens
  - [x] Loop detection: same tool + same args repeated → stop with a clear reason
- **Thu — guardrails & budgets**
  - [x] `create_ticket` behind PydanticAI deferred tool approval (replaces `input()` + lock)
  - [x] Per-run budget: request cap + token/cost cap with a clean stop and partial report
  - [x] Prompt-injection test: instruction hidden in a log field (e.g. feature name / error text)
  - [x] Golden set → 25+ (27, all pass): failure-derived cases (parallel tickets, injection, gateway error),
        multi-waste feature, borderline thresholds; new waste types `context_bloat`, `duplicate_calls`
  - [x] Weakened-agent check: drop `estimate_savings` → score must fall (27/27 → 8/27)
- **Fri — ship (deadline 6 PM IST, submit from WSL)**
  - [x] Harness diagram in README; avg cost + latency per run table
  - [x] DECISIONS.md: each harness change with before/after; Week 2 reflection
  - [x] `bootcamp-submit` from WSL: submitted 2026-12-11, score 94/100; write-up submitted

---

## Week 3 — Evals (Dec 14–18)

Goal: show with numbers how good the agent is, where it fails, and how much it improved.

- **Mon — design:** dimensions = detection precision/recall, savings accuracy (±10%),
  false alarms on clean features, safety, efficiency; 50+ cases; dev / held-out split.
- **Tue — graders:** code checks first (exact match, schema, ±10%); LLM-as-judge for
  recommendation quality; hand-label 15–20 cases, record judge agreement.
- **Wed — path, not just answer:** trajectory checks (right tools, order, no wasted steps);
  run 3× for variance; baseline report; **weaken the agent (disable `get_pricing`, smaller
  model) and confirm scores drop**; model-swap table via subAPI.
- **Thu — improve with evidence:** top 2 failure categories; one change at a time;
  regression check; before/after table.
- **Fri — ship:** held-out run once, honest report; EVALS.md; 10-min demo; submit.

Demo idea for Dec 19: live question → report; one hard case (injection + multi-waste);
eval numbers; bonus — the auditor audits its own trace logs (dogfooding).

### Week 3 revised plan (2026-12-16): Mon/Tue missed, compressed into Wed–Fri

Also covers the Week 2 grader feedback (94/100): playbook failure categories with per-category
pass rates, explicit backoff tested with mocked 502s, each cap justified by a measured run,
a per-step cost table, and a long-run truncation test.

- **Wed: design + failure categories**
  - [x] Golden set 27 → 50+ cases, each tagged with a dimension (detection, savings, clean, safety, efficiency); dev / held-out split (~35 / 15)
  - [x] New cases must be hard enough to fail sometimes (ambiguous questions, wrong-type data, tail features, multi-waste): at 27/27 there is nothing to categorise
  - [x] `run_evals.py`: add `--split`, `--repeat N`, `--model`
  - [x] Failure classifier from traces: wrong tool, bad arguments, gave up, looped, hallucinated
  - [x] Trajectory checks: required tools called, order, no wasted or repeated steps
  - [x] Eval report shows pass rate per dimension and per failure category
- **Thu: graders + variance + weaken**
  - [x] LLM-as-judge for fix quality; Agnes hand-labels 15–20 cases (labelling sheet provided; Claude does not label); record judge agreement: judge vs generator truth 16/16; human check skipped this week (first pass invalid)
  - [x] Run the dev set 3×: mean ± spread for score, cost and latency
  - [x] First check which model names subAPI accepts (`curl http://127.0.0.1:8787/v1/models`): local, codex, claude
  - [x] Weaken detection: `get_call_stats` alone → still 40/40 (agent used scan_features); both signal tools removed → 11/40, detection 0/15 (done Wed)
  - [x] Model-swap table (10 cases): Sonnet (default `claude`) 30/30 $0.071; Haiku 10/10 $0.004
  - [x] Found: default `claude` is Sonnet, not Opus; all $ estimates were 2× high; fixed, cap $0.50 → $0.25
  - [x] Explicit retry backoff + unit test with mocked 502 responses
- **Fri: improve with evidence + ship**
  - [x] Fix the top 2 failure categories, one change at a time; regression check; before/after table (no failures to fix; tried Haiku for cost instead: dev tie, held-out 13/15 vs 15/15, rejected)
  - [x] Held-out set run once; honest report: Sonnet 15/15, Haiku 13/15
  - [x] EVALS.md: dimensions, graders, judge agreement, variance, per-step cost table, cap justification
  - [x] Long-run: explained in DECISIONS why no truncation/persistence is needed (max 5 calls / 64k tokens of caps 12 / 120k); README / DECISIONS updated
  - [x] Write-up (docs/writeup_week3.md, .docx, PDF in Downloads); answers in docs/submission_week3.md
  - [ ] `bootcamp-submit` from WSL by 6 PM IST Fri
