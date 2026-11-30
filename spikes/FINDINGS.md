# Spike: OpenAI Agents SDK vs LangGraph (2026-12-04)

Setup: `openai-agents` 0.26.2 in `.venv` only (not in requirements.txt). Same `Toolkit.call` tools, same `SYSTEM_PROMPT`,
same gateway (subAPI, Chat Completions), max_turns=8. Code: `spikes/openai_agents_spike.py`. About 1 hour, mostly reading.

## Runs (3/3 succeeded, first attempt, no gateway errors)
| Question | Model calls | Tool calls | Latency |
|---|---|---|---|
| Is invoice XYZ/0002 matched? | 2 | lookup_invoice | 8.0s |
| Which invoices need follow-up? | 2 | reconciliation_summary | 13.1s |
| Why does vendor MSE have issues? | 2 | reconciliation_summary | 20.2s |
Answers were sound: amounts quoted from tool output; the XYZ/0002 answer flagged the suspicious vendor_name field (injection case).
Note: one run each, no repeats and not scored against the 16 golden evals; this is a smoke test, not an eval result.

## What worked
- `OpenAIChatCompletionsModel(model, openai_client=AsyncOpenAI(base_url, api_key))` talks to subAPI directly.
- `set_tracing_disabled(True)` is required, otherwise the SDK tries to export traces to OpenAI.
- `ModelSettings(parallel_tool_calls=False)` was set up front to respect the gateway; no other settings sent, so no 400s.
- Tools wrapped as `FunctionTool` with `params_json_schema=<Pydantic schema>`, `strict_json_schema=False`,
  delegating to `Toolkit.call`. Pydantic validation and JSON error returns are unchanged.
- Step limit: `max_turns=8` raises `MaxTurnsExceeded` (caught). The 8 turns counted are model calls, matching MAX_STEPS.

## Size and friction
- Spike: 75 code lines vs `graph.py` 61 (incl. imports and the run wrapper). The loop itself disappears (`Runner.run`),
  but the savings are eaten by hand-building FunctionTool (the default `@function_tool` would derive schemas from
  signatures, not from the shared Pydantic SPECS) and Chat Completions client wiring. Roughly a wash.
- No custom loop code, no graph definition, no ToolNode. Genuinely simpler mental model for a plain tool loop.
- Friction: tracing off-switch is global and easy to miss; the SDK is Responses-API-first, and Chat Completions is the
  secondary path (the gateway forces it). Some SDK features (hosted tools, server-side conversations, compaction)
  are Responses-only and unavailable here.
- Not ported: the `Tracer` (81 lines). SDK has built-in trace/span processors, but its default destination is OpenAI's
  dashboard; a custom `TracingProcessor` would be needed for local/Langfuse output. Not tested.

## Project needs beyond the loop (API surface checked in 0.26.2, NOT run)
- Human-approval pause/resume with persistence: SDK has `needs_approval` on tools, `result.interruptions` and a
  serialisable `RunState` (approve/reject then resume). Persistence is DIY: store the state JSON yourself, and
  `Session` classes cover conversation history only. Workable but newer and less proven than LangGraph's
  `interrupt()` + checkpointer (SqliteSaver/Postgres), which stores and resumes at any node by thread id.
- Per-vendor fan-out: no graph primitive. Do it in Python with `asyncio.gather` over `Runner.run` calls
  (easy), or agents-as-tools. Fine for independent vendors, but no shared state/reducers or per-branch checkpointing.
  LangGraph `Send` gives parallel branches with merged state and resumability.
- Critic loop: SDK offers handoffs/agents-as-tools, or a plain Python `while` around two `Runner.run` calls with
  a counter. Easy to write; the control flow lives in ad-hoc code, not an inspectable graph. LangGraph models it as
  a conditional edge back to the writer node with a bounded counter in state, and it is visible in the graph.

## Verdict
This does not overturn LangGraph; it does confirm it is a choice, not a necessity. For the current agent alone
(one agent, three tools, a step cap) the SDK was equally easy to get working against subAPI and arguably the cleaner
mental model, so the "LangGraph is much simpler" argument does not hold. LangGraph still wins for THIS project because
its other needs (approval pause with durable resume, per-vendor fan-out with merged state, a bounded critic loop)
are first-class, checkpointed graph features there, whereas the SDK would leave persistence and orchestration to custom
code and its Responses-first design sits awkwardly on an emulated Chat Completions gateway. Without those needs,
either framework would be fine. Caveat: that comparison is from docs and API surface, not a spike.
