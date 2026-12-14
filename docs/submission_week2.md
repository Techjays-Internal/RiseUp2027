# Week 2 submission answers (draw form)

**1. Framework used:** PydanticAI (same as Week 1). This week I used more of it: deferred tool
approval, `agent.iter`, `capture_run_messages` and `FunctionModel` for tests.

**2. Real-time use case & harness**
- Use case: the LLM Spend Auditor. An engineering lead asks "Where are we wasting money on LLM
  calls?" The agent investigates a month of gateway logs, finds 5 kinds of waste, prices each one in
  dollars with a deterministic tool, and suggests fixes.
- The harness has five parts:
  - a pre-flight data check;
  - gateway retry with backoff;
  - one wrapper on every tool call (timing, exception → error data, size cap, loop guard);
  - a per-step budget (12 requests / 120k tokens / $0.50) with a partial report;
  - human approval for `create_ticket` through deferred tools.
- Every outcome, including stops, writes a JSONL trace with estimated cost.

**3. What's working + latency / guardrail lessons**
- Working:
  - 27/27 eval cases, including multi-waste, two new waste types, 65 features, prompt injection,
    5 parallel tickets denied, and gateway down.
  - The weakened agent (no `estimate_savings`) drops to 8/27.
  - break_it: 5 crashes → 0.
- Latency and cost:
  - About 24 s and ≈ $0.12 estimated per run (≈23k tokens, 3.8 model calls). Model time is
    ~95%; tools take under 1 s.
  - The 65-feature "audit everything" run went from 151.6k tokens / $0.78 to 21.5k / $0.12.
- Guardrail lessons:
  - Moving to a framework removed my raw loop's exception safety net.
  - The agent skipped 60 of 65 features silently until I made it state its coverage.
  - Resuming after approval broke the HTTP client's event loop. Only the real-gateway eval caught
    it; the fake-model tests didn't.

**4. Where I need help / blockers**
- Week 3 evals: what's a good way to weaken *detection* (not just the savings maths) so I can show
  the detection cases are hard enough? The options I see are a smaller model or removing
  `get_call_stats`.
- What agreement level with human labels is "good enough" for an LLM-as-judge grading fix quality?
