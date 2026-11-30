# Week 1 submission answers (draw form)

**1. Framework used:** Other: PydanticAI
(LangGraph was shortlisted but its native `uuid_utils` DLL is blocked by Windows Smart App Control
on my laptop; spiked OpenAI Agents SDK vs PydanticAI, both 15/15 on evals, chose PydanticAI.)

**2. Real-time use case & architecture**
- Use case: LLM Spend Auditor. An engineering lead asks "Where are we wasting money on LLM calls?"
  The agent investigates a month of LLM gateway logs, finds waste (overkill model, no prompt
  caching, retry storms), calculates the dollar cost of each, and suggests fixes.
- Architecture: a PydanticAI agent with 5 tools (4 read tools plus 1 write tool, `create_ticket`,
  which needs a human y/N). It returns a typed `Report` and runs through subAPI, a local
  OpenAI-compatible gateway. Every run writes a JSONL trace of model calls, tool calls, tokens and latency.

**3. What's working + latency / guardrail lessons**
- Working: 15/15 eval cases pass against an exact oracle from the synthetic data generator.
  Precision 1.0, recall 1.0, 0 false alarms, savings within ±10%.
- Latency: about 24 s average per run (3.7 model calls, ~21k tokens). About 4 s per call is
  subAPI overhead from CLI start-up. Parallel tool calls keep a run to around 4 model calls.
- Guardrails: the dollar maths is done by a deterministic tool, not the model, and there is a
  12-request cap per run.
  - Tickets are created only after a human says y.
  - Lesson: PydanticAI runs tool calls in parallel threads. Three y/N prompts collided and killed
    the run. Fixed with a lock; moving to deferred tool approval in Week 2.

**4. Where I need help / blockers**
- Windows Smart App Control blocks unsigned native code on my laptop: LangGraph's `uuid_utils` DLL
  and the `bootcamp-submit` Windows installer. The facilitator suggested WSL, which works; I'll
  re-test LangGraph there.
- The eval set is too easy (two frameworks both scored 15/15). I'd like advice on designing harder
  agent eval cases.

**5. Fallback recording:** 2-min screen recording of the main question, the trap question and the
ticket y/n/y run, plus the trace file.
