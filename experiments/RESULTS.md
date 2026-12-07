# Wednesday Spike Results (measured 2026-12-02)

All runs used the same subAPI endpoint (`http://127.0.0.1:8787/v1`, model `claude`), the same MFapi.in tools (`MutualFundTools`), the same tool descriptions, the same system prompt, and the same question. **Each scenario was run once**, so latency and token counts are single samples and vary between runs (for example, whether Claude fetches one NAV or two). Raw traces and logs are in `traces/experiments/` (git-ignored).

## Versions and install

| | LangChain | LangGraph (standalone) | CrewAI |
|---|---|---|---|
| Packages | `langchain 1.5.2`, `langchain-openai 1.8.5` | `langgraph 1.2.25` | `crewai 1.15.47` |
| Dependency tree from scratch (`pip --dry-run --ignore-installed`) | 44 packages | 38 packages | 119 packages |
| Install into our `.venv` | 7 s, +23 packages (this includes `langgraph`) | 0 s (already installed by LangChain) | 98 s, +84 packages |
| Conflicts | none | none (still installs `langchain-core`) | **downgraded `openai` 3.62.2 → 2.54.0**, `pydantic` → 2.12.5, `httpx` → 0.28.1; `pip check` clean; Tuesday's 45 tests and a live run still pass |

## Code size (spike file only, excluding docstrings, comments and blank lines)

| Spike | Lines | What the lines are | Also relies on |
|---|---|---|---|
| LangChain | 108 | agent ≈ 35, tools ≈ 10, callback tracing ≈ 45, S2 helper ≈ 15 | `MutualFundTools` |
| LangGraph | 89 | state + 3 nodes + 2 routers ≈ 55, runner/stream tracing ≈ 25, S2 helper ≈ 5 | Tuesday's `LLMService` (79), `ToolRegistry` (111), `definitions` (54), `MutualFundTools` |
| CrewAI | 187 | 2 tools as `BaseTool` ≈ 40, event listener ≈ 50, strict workaround ≈ 12, single + multi crews ≈ 55, runner ≈ 20 | `MutualFundTools` |
| Tuesday raw loop (baseline) | ≈ 360 | loop 120 + tracing 147 + LLM service 79 + registry 111 (non-blank, incl. docstrings) | `MutualFundTools` |

## Integration with subAPI

| | Result |
|---|---|
| LangChain | Worked on the first run with no workaround. `ChatOpenAI` leaves out `temperature`, `stop` and `max_tokens` when they are not set (verified in source). |
| LangGraph | Worked on the first run. It uses the plain OpenAI SDK, the same client as Tuesday. |
| CrewAI | **Failed on the first run.** Every call returned HTTP 400 "Strict native function calling is unavailable". CrewAI's native OpenAI provider hardcodes `"strict": True` on every tool, with no setting to turn it off. Fixed in the spike by subclassing `OpenAICompletion` and overriding a private method to remove `strict`. Changing the gateway (`SUBAPI_IGNORE_UNSUPPORTED_PARAMS=true`) was not needed. CrewAI retried the 400 six times before failing, although `max_retries=0` was set on the LLM. |

## S1: "Find HDFC Top 100 Fund and tell me its latest NAV." (limit 5)

| | Status | Model calls | Tool calls | Tool sequence | Wall time | Tokens | Grounded? |
|---|---|---|---|---|---|---|---|
| Tuesday raw loop (2026-12-02 live test) | completed | 4 | 4 | search → search → NAV ×2 | ≈ 17.5 s | 17,739 | yes |
| LangChain | completed | 4 | 3 | search "HDFC Top 100 Fund" → search "HDFC Large Cap Fund" → NAV 119018 | 15.3 s | 16,302 | yes: code from search, NAV 1299.188 and date 01-12-2026 in the answer |
| LangGraph | completed | 4 | 3 | search "HDFC Top 100" → search "HDFC Large Cap" → NAV 102000 | 15.0 s | 13,170 | yes: NAV 1191.778, 01-12-2026 |
| CrewAI single agent | completed | 4 | 4 | search → search → NAV 102000 + 119018 | 16.4 s | 18,067 | yes: both NAVs and the date |
| CrewAI multi-agent (researcher → writer) | completed | 5 | 4 | search → search → NAV ×2, then writer | 46.8 s* | 20,910 | yes: both NAVs and the date |

\*In this run MFapi.in was slow (tool calls took 0.7–3.5 s instead of ≈ 0.1 s), and model calls 3 and 4 took ≈ 11 s each. The extra writer call adds one model call (4.4 s, 2,189 tokens).

All four frameworks let the model choose the tools, recovered from the empty "HDFC Top 100" search by trying "HDFC Large Cap", and used scheme codes returned by the search.

## S2: invalid tool arguments (sent through each framework's tool layer)

| Call | LangChain (`ToolNode` default) | LangGraph (Tuesday `ToolRegistry`) | CrewAI (agent loop) |
|---|---|---|---|
| `scheme_code="abc"` | error sent to the model | error sent to the model | error sent to the model |
| `scheme_code="102000"` | converted to int, runs | converted to int, runs | converted to int, runs |
| `search_mutual_funds({})` | error sent to the model | error sent to the model | error sent to the model |
| `query=""` | **passes**; MFapi.in returns HTTP 400 | rejected ("must be a non-empty string") | **passes**; MFapi.in returns HTTP 400 |
| extra arg `limit=5` | **silently ignored** | rejected ("Unexpected argument") | **silently ignored** |

Notes:
- LangChain's default handler (`_default_handle_tool_errors`) returns only argument-validation errors to the model. **Any other exception raised by a tool is re-raised and ends the run.** Our tools never raise because they return structured errors, but a new tool that raises would crash the agent unless `handle_tool_errors` or `ToolErrorMiddleware` is configured.
- In CrewAI, calling `BaseTool.run()` directly raises on invalid arguments. Inside the agent loop, `agent_executor._execute_single_native_tool_call` catches the exception and sends "Error executing tool: …" to the model.

## S3: MFapi.in unreachable (`MFAPI_BASE_URL=http://127.0.0.1:9`)

| | Status | Model calls | Behaviour |
|---|---|---|---|
| LangChain | completed | 2 | Explained the connection error, did not invent a code or NAV, offered to retry |
| LangGraph | completed | 2 | Same |
| CrewAI single | completed | 2 | Same |
| CrewAI multi | completed | 3 | Explained the connection error, but one bullet in the writer's answer says "the search returned no results", which is slightly inaccurate |

In every framework the tool returned a structured `connection_error` (from `MutualFundTools`), so none of the runs crashed.

## S4: step limit lowered to 2 model calls

| | Mechanism | Model calls made | Status reported | Final message |
|---|---|---|---|---|
| LangChain | `ModelCallLimitMiddleware(run_limit=2, exit_behavior="end")` | 2 | detected (injected message) | "Model call limits exceeded: run limit (2/2)", which is technical and not user-friendly |
| LangGraph | own `stop_at_limit` node + `recursion_limit` backstop | 2 | `max_iterations_reached` | our own message |
| CrewAI single | `Agent(max_iter=2)` | **3** | reported as completed | an extra forced "final answer" call; the answer correctly said no NAV was retrieved |
| CrewAI multi | `max_iter=2` per agent | 4 | reported as completed | the limit applies per agent, not per run |

## Observability

| | Hook used | Model latency and tokens | Tool arguments, results and latency | Notes |
|---|---|---|---|---|
| LangChain | `BaseCallbackHandler` (`on_chat_model_start`, `on_llm_end`, `on_tool_*`) | yes (`usage_metadata`) | yes | LangSmith is optional; it was not used |
| LangGraph | values recorded in nodes + `stream_mode=["updates","values"]` | yes (from the OpenAI SDK) | yes | gives the node path with timings, e.g. `call_model@2928ms -> run_tools@3069ms -> …` |
| CrewAI | `BaseEventListener` (`LLMCallStarted/Completed`, `ToolUsageFinished/Error`) | yes | yes (`started_at`/`finished_at` on events) | telemetry is **on by default** (we disabled it). In the multi-agent run, `crew.usage_metrics` reported 10 requests and 41,820 tokens while the event trace showed 5 calls and 20,910 tokens, exactly double. The likely cause is the shared `LLM` object being counted once per agent; this was not confirmed. |
