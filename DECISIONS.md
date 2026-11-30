# DECISIONS — Territory Coverage Agent (Week 1)

A running, dated log of the engineering decisions, the spikes behind them, and
the limitations each spike hit. Newest first.

---

## 2026-12-07 — Model-selected tools + inline tracing

**Decision:** The ranking step is now a **model-driven tool-calling loop**
(`backend/app/coverage/agent_loop.py`), not a single ranking call. The model
chooses which tools to call to investigate an absence event before it ranks
anyone.

**Tools exposed** (declared JSON schemas, `backend/app/coverage/tools.py`):
`get_territory_requirements`, `list_candidate_sos`, `check_availability`,
`get_so_history`, `score_candidate`. The model typically calls
territory-requirements + list-candidates first, then availability/score on the
promising few, then ranks.

**Spike + limitation hit:** the obvious OpenAI-style loop — echo the assistant
`tool_call` message back with the `tool` results — **fails on Gemini 3.x via the
Vertex OpenAI-compat endpoint**: `400 … Function call is missing a
thought_signature in functionCall parts`. Gemini wants its opaque
`thought_signature` round-tripped, which the OpenAI SDK doesn't surface cleanly.
**Resolution:** don't replay the functionCall at all — fold each tool result
into a running *evidence* text block and re-ask with `tools=` still attached, so
the model keeps choosing tools each turn (genuinely multi-step) without an
echoed functionCall. Deduped by `(tool, args)`; bounded by `MAX_STEPS`.

**Tracing:** every run returns an inline `trace` (per LLM turn: tokens in/out +
latency; per tool: args + latency + a result summary) and a `trace_summary`, in
the report — **no Langfuse / external setup required**. Langfuse remains an
optional add-on when its keys are set.

---

## 2026-12-07 — Framework-free control group has real tools

**Decision:** `backend/variants/raw_tool_loop.py` is the framework-free control
for the framework decision — the **same tools**, but the loop, max-steps budget,
hold/recommend branch and deterministic fallback are **hand-wired**, no
LangGraph. Runnable: `python -m variants.raw_tool_loop EVT-0001`.

**What was tedious to hand-roll (vs LangGraph):**
- Ad-hoc dict state threaded by hand — a renamed key fails silently downstream;
  LangGraph's typed `CoverageState` channels catch that.
- The retry / hold / fallback is a nest of `if/else` at the bottom of the
  function; in LangGraph these are declarative edges (`route_after_rank`,
  `route_after_load`) you can read and draw.
- Loop termination is fragile — mishandle the "no tool calls" turn and you
  either spin to the step cap or exit with no ranking.
- No built-in trace/visualisation; you accumulate it manually.

**What was nice:** zero dependencies, trivial to step through in a debugger, the
whole agent is one readable file. For *this* flow (3 real branches + a retry
cycle) the graph earns its keep; for a flat one-shot call it would be overkill.

---

## 2026-12-05 — Framework choice: LangGraph (with three spikes)

**Decision: LangGraph** for the framework version (`backend/app/coverage/graph.py`),
because the flow needs real control structure, not one LLM call:

1. **A genuine hold state** — top candidate below `HOLD_CONFIDENCE_THRESHOLD`
   parks the event for manager review instead of forcing a guess (`decide()`).
2. **A genuine retry cycle** — an invalid ranking loops back with the error
   appended, bounded by `MAX_RETRIES`, before the deterministic fallback
   (`route_after_rank()`, the `rank → rank` self-edge).
3. **A guarded "no candidates" short-circuit** that skips the model entirely on
   an empty shortlist (`route_after_load()`).

**Spikes run** (all against the same eval cases, `backend/variants/`):
- `langgraph_variant.py` — chosen. The hold/retry/branch are first-class edges.
  A bug it *caught*: an off-by-one in the retry counter surfaced immediately as
  an extra visible `rank → rank` hop, where in a flat loop it hid as "one more
  silent attempt."
- `pydantic_ai_variant.py` — clean typed outputs, but wiring the hold/retry as
  control flow fought the "agent = one typed call" model; and installing it
  pinned an incompatible Starlette that **broke FastAPI's `on_startup`**, so it
  was isolated to its own venv.
- `thin_loop_variant.py` — a framework-free single ranking call + retry. Fine,
  but it had **no tool round-trip** and re-implemented branching by hand — the
  gap now filled by `raw_tool_loop.py` above.

**Reflection — what the framework made easy vs what got in the way:**
- *Easy:* the three branches read as a diagram; retries/holds are edges, not
  buried `if`s; typed state channels caught key-name drift; swapping the `rank`
  node's internals (single call → tool loop) left the hold/fallback structure
  untouched.
- *Got in the way:* an extra dependency and vocabulary for what is still a small
  graph; `invoke()` hides per-node timing (hence the explicit inline trace); and
  node functions must return the whole state dict, which is verbose.
