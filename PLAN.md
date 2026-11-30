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
- [ ] Write-up template + form; `bootcamp-submit` by 6 PM IST

---

## Week 2 — Harness (Dec 7–11)

Goal: the agent survives the real world — tools fail gracefully, context stays under control,
risky actions are guarded, every run is observable and costed.

- **Mon — find where it breaks:** review week 1 feedback (top 3 issues); run golden set and
  categorise failures (wrong tool, bad args, gave up early, looped, hallucinated); add per-step
  tokens/latency/cost to the trace.
- **Tue — harden tools:** schema validation of tool inputs; timeouts + retry with backoff;
  errors returned in a form the model can act on; manual tests (kill a tool, malformed data, empty result).
- **Wed — context & state:** system prompt vs fetched on demand; cap large tool results
  (e.g. max 50 rows + summary); truncate/summarise old steps; loop detection; test on 50k+ rows.
- **Thu — guardrails & budgets:** per-run step + cost cap with clean stop; `create_ticket`
  requires confirmation; prompt-injection test through a log field; golden set 25+;
  add waste types `context_bloat`, `duplicate_calls`.
- **Fri — ship:** harness diagram in README; avg cost + latency per run; DECISIONS.md; submit.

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
