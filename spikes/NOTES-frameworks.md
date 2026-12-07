# Framework choice for Luna (Wednesday: research and choose)

**Recommendation: LangGraph** (explicit `StateGraph`, not the prebuilt agent). It is the only one of the three with general explicit state, a checkpointer, and `interrupt()` that can pause anywhere. Luna needs those for the Week 2 human confirmation. It also worked through subAPI first time. The OpenAI Agents SDK is a close second and was just as easy to run.

**No LangGraph blocker with subAPI.** One warning for the main agent: `langgraph.prebuilt.create_react_agent` is deprecated in LangGraph 1.x (*"moved to `langchain.agents` … to be removed in V2.0"*), and the `langchain` package is not installed. Build the graph by hand, as `spike_langgraph.py` does.

## 1. What Luna needs

1. **Works through subAPI**: Chat Completions only (the Responses API returns 501), emulated tool calls, no `strict: true`, no tools combined with `response_format`.
2. **Human confirmation / interrupt** before risky actions (Week 2: applying a fix).
3. **Explicit state and checkpointing** (resume a paused run, inspect what happened).
4. **Per-step hooks** to trace tokens and latency into `runs/<id>.jsonl` (DESIGN §9).
5. **Max-steps control** (`LUNA_MAX_STEPS=12`).
6. **Final structured result via a tool call** (`submit_options`, which re-verifies in code).
7. **Readable code** that a bootcamp reviewer can follow.
8. **Maturity and docs.**

## 2. Comparison

| Need | LangGraph 1.3.1 (+ langchain-openai 1.8.8) | OpenAI Agents SDK 0.27.0 | Pydantic AI 2.80.0 |
|---|---|---|---|
| 1. subAPI (Chat Completions, emulated tools) | ✅ Worked first time. `ChatOpenAI` picks Chat Completions by default for plain function tools (`_use_responses_api` → False). `bind_tools(TOOL_SCHEMAS)` reuses our schemas as they are. | ✅ Worked first time with `OpenAIChatCompletionsModel` + `AsyncOpenAI`. Two traps: `@function_tool` defaults to `strict_mode=True` (sends `strict: true`, which subAPI rejects with 400), and `output_type` becomes `response_format` (which can't be combined with tools on subAPI). Avoided both with raw `FunctionTool(strict_json_schema=False)`. | ✅ Worked first time with `OpenAIChatModel` + `OpenAIProvider(openai_client=…)`. Structured output used a `final_result` tool call, which subAPI's emulation handled. |
| 2. Human confirmation | ✅✅ `interrupt(payload)` anywhere in a node, then `Command(resume=…)`. Needs a checkpointer. Tested live. | ✅ `needs_approval=True` per tool, then `result.interruptions`, `state.approve(item)`, re-run. Tested live. Covers tool calls only, not arbitrary points. | ✅ `requires_approval=True` → `DeferredToolRequests` → resume with `DeferredToolResults`. Not tested live. |
| 3. Explicit state, checkpointing | ✅✅ Typed graph state. Checkpoint per super-step (8 per run). `get_state`, `get_state_history` (time travel). `InMemorySaver` is built in; SQLite/Postgres savers are extra packages, not installed. | ⚠️ No general checkpointer. `RunState.to_json()/from_json()` covers approval pauses; `SQLiteSession` stores chat history. | ⚠️ Message history is serialisable. Durable runs need Temporal/DBOS/Prefect integrations. |
| 4. Per-step hooks (tokens, latency) | ✅ Time the model call inside the node; tokens on `AIMessage.usage_metadata`. Also callbacks / `stream_mode="updates"`. LangSmith is optional. | ✅✅ `RunHooks.on_llm_start/on_llm_end` (`response.usage`), `on_tool_start/end`; run totals on `context_wrapper.usage`. Built-in tracing exports to OpenAI unless disabled (`set_tracing_disabled(True)`). | ✅ `result.usage` (incl. `cache_read_tokens`); `agent.iter()` for node-by-node; OpenTelemetry/Logfire. Prints a large banner unless `PYDANTIC_AI_NO_BANNER=1`. |
| 5. Max steps | ✅ `steps` counter in state + `recursion_limit` backstop. | ✅ `max_turns` → raises `MaxTurnsExceeded`. | ✅ `UsageLimits(request_limit=…)`. |
| 6. Final result via `submit_options` tool | ✅ Route to `END` once `session.done`. | ✅ `tool_use_behavior=<fn>` returns final output once `session.done`. | ✅ An output function (`output_type=[submit_fn]`) is offered as a tool, and calling it ends the run. Not tested; the plain `output_type` tool call was. |
| 7. Readability | ⚠️ Most wiring: nodes, edges, router functions. Explicit, though, and it matches the DESIGN loop one-to-one. | ✅ Compact: agent + tools + hooks. Approval loop is short. | ✅✅ Shortest. Decorator tools with typed deps. |
| 8. Maturity, docs | ✅✅ 1.x, large user base, deep docs on interrupts and persistence. API churn: prebuilt moved to `langchain.agents`. | ✅ Active, good docs, but Responses-API-first; Chat Completions is the second path. | ✅ Good docs, fast-moving releases. |
| **Fit for Luna** | **Best** (needs 2, 3 decide it) | Close second | Good for structured calls; weaker for stateful HITL |

## 3. Spike results (live, subAPI at 127.0.0.1:8787, model `claude`, scene S01, "Fix clash C1")

Both spikes use the same three tools (`inspect_clash`, `try_fix`, `submit_options`), all run through `luna.tools.call(session, …)` on `Session.for_scene("S01")`. Both write a DESIGN §9 trace with `luna.trace.Tracer` and gate `submit_options` behind a human confirmation (auto-"yes" when stdin is not a TTY). Each spike took well under its 45-minute box and worked on the first live run.

```
uv sync --extra spikes
uv run --extra spikes python spikes/spike_langgraph.py
uv run --extra spikes python spikes/spike_agents_sdk.py
uv run --extra spikes python spikes/spike_pydantic_ai.py
```

| Run | End to end? | Model calls | Tokens in / out | Wall time | Options submitted (all `verified: true`) |
|---|---|---|---|---|---|
| LangGraph #1 | ✅ `fixed`, interrupt → resume | 3 | 16,693 / 1,765 | 17.4 s | 2 |
| LangGraph #2 | ✅ `fixed`, interrupt → resume | 3 | 11,805 / 1,316 | 14.2 s | 2 |
| Agents SDK #1 | ✅ `fixed`, approval → resume | 4 | 16,430 / 1,468 | 17.8 s | 2 |
| Agents SDK #2 | ✅ `fixed`, approval → resume | 3 | 17,785 / 1,908 | 18.1 s | 2 |
| Pydantic AI #1 / #2 | ✅ 1 tool call + structured output | 2 / 2 | 4,541 / 310 · 4,553 / 297 | 6.4 s / 6.0 s | n/a (brief only) |

All four main runs submitted the same two options: **move D1 dz −382** (25 mm under the beam, 18 mm above the void bottom), and **resize D1 to 800×300 + dz −282**. Three of the four runs also tried a web opening; `try_fix` rejected it (`opening_not_allowed`), and the model moved on. Traces: `runs/20261210-1242*-S01-spike-*.jsonl`.

**Lines of code** (excluding blanks, comments and docstrings): LangGraph 67, Agents SDK 66, Pydantic AI check 32.

**Setup friction and errors**: none at run time. No 429s, no 400s, no retries. The friction was all up front:
- **LangGraph**: none with subAPI. Gotcha: on resume, LangGraph re-runs the interrupted node from the top. So `interrupt()` must come *before* any tool side effects in that node (the spike checks for `submit_options` first). Otherwise `try_fix` calls in the same batch run twice.
- **Agents SDK**: you must use `OpenAIChatCompletionsModel` (the default model is Responses → 501). You must call `set_tracing_disabled(True)`, or it tries to export to `api.openai.com/v1/traces/ingest`. `@function_tool` would send `strict: true` (400 on subAPI), so we used `FunctionTool(strict_json_schema=False)`. Don't use `output_type` with tools (it becomes `response_format`).
- **Pydantic AI**: none. Cosmetic only: a startup banner, and `result.usage()` is now a property.

**Token usage is exposed** in all three, read from subAPI's `usage`. LangGraph: `AIMessage.usage_metadata` per call. Agents SDK: `ModelResponse.usage` in `on_llm_end`, plus `context_wrapper.usage` totals. Pydantic AI: `result.usage`. ⚠️ subAPI's numbers are noisy: the `submit_options` step sometimes reports about 2× the input tokens and takes about 9.6 s instead of about 5 s (LangGraph run #1: 9,787 in; SDK run #2: 10,843 in, with near-identical context to the other run's about 4,700). It hit each framework once, so it is gateway-side (maybe a retry in its tool-call emulation), not framework cost. Don't compare frameworks on single-run token counts.

**How a human confirmation would be done**
- *LangGraph*: `value = interrupt({...})` inside a node, compiled with a checkpointer. The caller sees `get_state(cfg).interrupts`, asks the human, and calls `invoke(Command(resume=answer), cfg)`. For `luna apply` across processes, swap `InMemorySaver` for a persistent saver (`langgraph-checkpoint-sqlite`, a new dependency).
- *Agents SDK*: `needs_approval=True` (or an async predicate) on the tool. `result.interruptions` → `state = result.to_state()` → `state.approve(item)` / `state.reject(item)` → `Runner.run(agent, state)`. `state.to_json()` lets the pause outlive the process.

**How each step would be traced**
- *LangGraph*: measure `perf_counter()` around `llm.invoke` in the agent node, read `usage_metadata`, and call `Tracer.model_call`. Time each tool in the tools node and call `Tracer.tool_call`. The checkpoint history provides a replayable record.
- *Agents SDK*: `RunHooks` subclass, with `on_llm_start` to stamp time and `on_llm_end` to log latency, usage and tool names. Log tools in the `on_invoke_tool` wrapper (or `on_tool_end`). To keep SDK spans, use `set_trace_processors([...])` with a local processor instead of the OpenAI exporter.

## 4. Recommendation, trade-offs, risks

**Choose LangGraph.** On subAPI compatibility, max steps and final submission, LangGraph and the Agents SDK tied; both passed live with identical results and similar code size and latency. The deciding needs are **2 and 3**. Week 2 asks for a human confirmation that can pause a run and resume it later, possibly in another process. It also needs state we can inspect and replay. LangGraph gives both natively: `interrupt()` anywhere, checkpoint per step, `get_state_history`. The SDK's approval works only on tool calls and has no general checkpointer. LangGraph is also already a core dependency, and the main agent is being built on it.

**Trade-offs we accept**
- More wiring than the SDK (graph, router functions), and per-step tracing is hand-written in the node rather than a ready hook.
- The prebuilt agent is deprecated, so we own a small explicit graph (about 40 lines). That is better for readability anyway.

**Risks and how to handle them**
- *State that doesn't serialise*: the spike keeps `Session` (scene object) outside graph state. For a real checkpoint or resume, put serialisable fields in the state (scene id, tries, submission) or rebuild `Session` from them.
- *Node re-run on resume*: keep `interrupt()` first in its node, or in a dedicated `confirm` node, so tools never run twice.
- *Persistent checkpoints* need `langgraph-checkpoint-sqlite` (not in `pyproject.toml` yet). Add it only when Week 2 needs cross-process resume.
- *LangChain churn*: pin versions, and import only from `langgraph` and `langchain_core` / `langchain_openai`.
- *Gateway noise*: judge token and latency figures over several eval runs, not one.

**Fallback**: if LangGraph becomes a problem, the Agents SDK spike is a working drop-in (same tools, same tracer). Use `FunctionTool(strict_json_schema=False)`, `OpenAIChatCompletionsModel`, tracing disabled and no `output_type`. Pydantic AI is a good choice for single structured calls (for example, a clash-brief summariser), but not as Luna's main loop.
