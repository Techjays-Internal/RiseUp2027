# Technical Decision Log

This document records the important technical decisions made during the development of the AI-Powered Stock Market and Mutual Fund Research Agent, including the reasons, alternatives considered, and trade-offs.

## 2026-12-01 — Initial Project Scope

**Decision:**

Focus the initial implementation on Indian stock market historical data and mutual fund NAV analysis.

**Reason:**

The project requires retrieving financial information from external sources, selecting appropriate tools, processing the retrieved data, and generating meaningful responses.

Starting with a limited scope will allow us to build and evaluate the core agent workflow before introducing more complex features.

**Initial capabilities:**
- Search mutual fund schemes.
- Retrieve the latest mutual fund NAV.
- Retrieve historical mutual fund NAV.
- Retrieve historical stock prices.

**Deferred capabilities:**
- Real-time stock market streaming.
- Financial news analysis.
- Advanced technical indicators.
- Portfolio analysis and investment recommendations.

## 2026-12-01 — Financial Data Providers

**Decision:**

Use MFapi.in for mutual fund data and Alpha Vantage for stock market data.

**Reason:**

Both providers offer free access suitable for initial prototype development.

- MFapi.in provides mutual fund search and NAV history without requiring an API key.
- Alpha Vantage provides stock market data through a free API key with request limitations.

**Trade-offs and limitations:**
- Alpha Vantage has daily request limits on its free tier.
- Indian stock symbol and endpoint coverage must be verified.
- The initial implementation will focus on historical data rather than real-time market access.

## 2026-12-01 — Initial Technology Stack

**Decision:**

Use Python as the primary development language.

**Technologies under consideration:**
- Python for agent implementation and financial calculations.
- FastAPI for backend API development.
- Pandas and NumPy for financial data processing.
- SQLite for optional persistence.
- LangGraph, LangChain, and CrewAI for agent orchestration.

**Reason:**

Python provides suitable libraries for API integration, data processing, and agent development.

**Status:**

The agent framework has not yet been selected. Framework evaluation will be completed on Wednesday.

## 2026-12-01 — Agent-Based Architecture

**Decision:**

Build an agent that dynamically selects tools based on the user's question instead of implementing a fixed workflow for every query.

**Reason:**

Different financial questions require different data sources and operations. The agent should determine which tools are required, execute them, process their results, and generate a response.

**Initial tools:**
- search_mutual_funds
- get_mutual_fund_nav
- get_stock_history

## 2026-12-02 — Raw Agent Loop (Tuesday)

**Decision:**

Implement the first working agent as a hand-written Python loop, with no agent framework (no LangChain, LangGraph or CrewAI). Claude is reached through the local subAPI gateway using the standard OpenAI Python SDK. Tuesday's scope is limited to two mutual fund tools.

**Reason:**

Building the loop by hand shows exactly which work an agent framework would take over: conversation state, tool schemas, tool dispatch, validation, error handling, iteration limits and tracing. This gives Wednesday's framework comparison concrete material, not just marketing claims.

**LLM integration (subAPI + Claude):**
- `services/llm_service.py` wraps `openai.OpenAI(base_url=OPENAI_BASE_URL, api_key=OPENAI_API_KEY)` and calls `chat.completions.create` with `model=OPENAI_MODEL`, `tools` and `tool_choice="auto"`.
- All settings come from `.env` through `config.py`. Defaults are `http://127.0.0.1:8787/v1`, `local-dev` and `claude`.
- Verified live before building: the gateway is reachable, plain chat works, and tool calling works end-to-end. Claude returns standard `tool_calls`, and it uses `role: "tool"` results on the next turn.
- According to the subAPI README, function calling is an **experimental emulation** using a JSON envelope. **Parameter schemas are not validated by the gateway**, and `strict: true` is rejected. The app therefore validates all arguments itself and does not use `strict`.
- `max_retries=0` is the default (`LLM_MAX_RETRIES`), following subAPI's advice that automatic retries waste subscription allowance.
- Token usage is reported by subAPI and recorded per model call. If it were missing, the trace would show `unavailable`. It is never estimated.

**Tools implemented (MFapi.in, no API key):**
- `search_mutual_funds(query)` calls `GET /mf/search?q=` and returns scheme names and codes, capped at 20 with a `truncated` flag.
- `get_mutual_fund_nav(scheme_code)` calls `GET /mf/{code}/latest` and returns the NAV, NAV date, scheme name and fund house. NAV and date are passed through exactly as the API returns them.
- Errors are returned as structured results (`timeout`, `connection_error`, `http_error`, `not_found`, `unexpected_response`). They are never raised into the loop.
- Tool schemas (`tools/definitions.py`) are separate from the implementations (`tools/mutual_fund_tools.py`). `tools/tool_registry.py` links the two.

**How tool execution and conversation state are managed:**
- Conversation state is a plain Python `messages` list for one request: system prompt, then the user question, then each assistant message (including its `tool_calls`), then one `tool` message per `tool_call_id`.
- Each iteration makes one model call. If the response has tool calls, every call is passed to the registry: check the tool exists, parse the JSON arguments, validate against the schema (required fields, no extra fields, types, non-empty strings, positive integers, digit-string codes converted to int), then execute. The result is serialized back as a `tool` message.
- Tool and validation errors are returned to the model as tool results so it can recover. They do not crash the loop.
- The loop stops when the model replies without tool calls (`completed`), on a model or gateway error (`model_error`), on an empty reply (`empty_response`), or after `AGENT_MAX_ITERATIONS` model calls, which defaults to 5 (`max_iterations_reached`).
- The loop never hardcodes the order of tool calls. The model chooses.
- Every run produces a `RunTrace` containing: run ID, question, model, model and tool call counts, each tool's name, arguments, status, result and latency, model latency and token usage, errors, final answer and status. The CLI prints it, and `--save-trace` writes it as JSON to `traces/`.

**Test results (run on 2026-12-02):**
- 45 deterministic tests (mocked HTTP, scripted fake LLM) passed. They cover the tools, the registry and the agent loop.
- 5 live integration tests against the real subAPI gateway and MFapi.in (`evals/test_cases.json`) passed:
  - "Find HDFC mutual funds" made one search call, and the answer listed the API results.
  - "Latest NAV of HDFC Top 100 Fund" searched for "HDFC Top 100" with no results, searched again for "HDFC Large Cap", then made two NAV calls in one turn using codes 102000 and 119018 from the search. The answer included the NAV and date (01-12-2026) from MFapi.in. This took 4 model calls.
  - "Find HDFC Top 100 Fund and tell me its latest NAV" followed the same multi-step flow and passed.
  - "What is a mutual fund?" made no tool calls.
  - A non-existent fund got one search with empty results, and the agent reported nothing found without inventing a scheme.

**Challenges encountered:**
- **The fund was renamed.** HDFC Top 100 Fund is now HDFC Large Cap Fund, so MFapi search for "HDFC Top 100" returns `[]`. Claude used its own knowledge to try the new name. This works, but it depends on the model's knowledge being correct. The system prompt allows one alternative search but forbids inventing data.
- **MFapi reports unknown scheme codes as success.** It returns HTTP 200 with `status: SUCCESS` and empty `data`. Checking the HTTP status is not enough, so the tool checks for empty `data` and returns `not_found`.
- **Number formatting.** Claude reformats numbers (`1299.18800` becomes `1,299.188`), so grounding checks in the live tests have to normalise values before comparing.
- **The iteration budget is tight.** A rename plus a NAV lookup uses 4 of the 5 iterations (search, search again, NAV, answer). One more step would hit the limit.
- **Latency comes mostly from the model.** Model calls take about 3–14 s each through subAPI, while MFapi calls take about 0.1–0.3 s. A 4-step question takes about 20 s.
- **Prompt tokens grow on every iteration.** The whole history, including large search results, is resent each time.

**Limitations:**
- Command-line interface only. There is no FastAPI endpoint yet, and no memory across requests (each question starts a fresh conversation).
- No retry or backoff for MFapi or model errors. Failures are reported once.
- The argument validator only supports the small JSON-schema subset the tools use.
- Tools run one after another, even when the model requests several in one turn.
- Search results are capped at 20, so broad queries such as "HDFC" show only part of the list.
- Answers about renamed funds depend on the model's own knowledge to pick the alternative search term.
- Historical NAV, stock prices and analysis are out of Tuesday's scope.

**Manual work an agent framework could simplify (input for Wednesday):**
- **Conversation state:** building and appending `messages` by hand, converting assistant `tool_calls` back into OpenAI format, and matching every `tool_call_id` with a `tool` message.
- **Tool schemas:** writing JSON schemas by hand and keeping them in sync with the Python function signatures. Frameworks typically generate these from type hints or docstrings.
- **Tool execution:** looking up tools by name, parsing JSON arguments, validating them (the gateway doesn't), handling unknown tools, and wrapping exceptions.
- **Errors and retries:** deciding which errors go back to the model and which stop the run. Retry and backoff are not implemented yet. Writing them by hand means:
  - deciding which errors are worth retrying (timeouts, 5xx) and which are not (HTTP 400, invalid arguments);
  - backing off between attempts and honouring `Retry-After`;
  - not retrying after a subAPI usage-limit pause (HTTP 429), because retries burn subscription allowance;
  - applying the same policy separately to model calls and to each tool.
- **Streaming:** not implemented. Each answer appears only after the whole loop finishes, which is about 20 s for a multi-step NAV question. Doing it by hand means:
  - reading the response in chunks;
  - putting tool-call arguments back together from those chunks;
  - deciding mid-stream whether the reply is a tool call or a final answer;
  - streaming progress across several loop iterations, not just one model reply.

  subAPI also holds back tool calls until their full JSON arrives, even when streaming, so a tool-calling turn shows nothing until it is complete.
- **Iteration limits:** a custom loop counter and stop reasons. Frameworks provide recursion or step limits.
- **Tracing:** a custom trace object, latency timers, token aggregation and rendering. Frameworks offer callbacks or integrations (e.g. LangSmith).
- **Response handling:** telling tool calls apart from final answers, handling empty content and `finish_reason`, and converting SDK objects into plain data.
- **Testing:** a scripted fake LLM was needed to test the loop deterministically.

## 2026-12-03 — Agent Framework Evaluation

**Decision:**

Use **standalone LangGraph** (`langgraph`, `StateGraph`) with the standard OpenAI Python SDK for FundLens AI. Do not use LangChain's `create_agent` or CrewAI for now.

The spike code is in `experiments/` and the measured results are in `experiments/RESULTS.md`. Tuesday's raw loop in `backend/` was not changed and remains the baseline.

### 1. Why these three frameworks were shortlisted

- They are the most widely used open-source Python agent frameworks, all free, and all can call an OpenAI-compatible endpoint. That matters because we must keep using the local subAPI gateway.
- They cover three different levels of abstraction:
  - **LangChain:** a ready-made agent loop ("harness").
  - **LangGraph:** low-level graph orchestration.
  - **CrewAI:** role-based multi-agent collaboration.
- Tuesday's raw loop showed exactly what we would want a framework to handle: conversation state, tool schemas, validation, error handling, iteration limits and tracing.

### 2. The three frameworks in brief

- **LangChain (v1.5):** `create_agent(model, tools, system_prompt, middleware)` returns a ready-made model → tools → model loop. Tools are plain functions decorated with `@tool`, and their schemas are generated from type hints. Middleware adds limits, retries and error handling (`ModelCallLimitMiddleware`, `ToolRetryMiddleware`, `ToolErrorMiddleware`). Its agents are built on LangGraph: `langchain` depends on `langgraph`, and `create_agent` returns a compiled LangGraph graph.
- **LangGraph (v1.2):** a low-level orchestration runtime. You define a typed state with reducers, nodes, and conditional edges, and the graph runs them. It also offers a recursion limit, streaming (`updates`, `values`, `messages`, `debug`), checkpointers for persistence and human-in-the-loop, and per-node `RetryPolicy`.
  - The docs state "LangGraph does not require LangChain". The `langgraph` package still installs `langchain-core` as a dependency, but our spike imports no LangChain classes.
  - It provides no model client, tool schema generation or argument validation of its own.
- **CrewAI (v1.15):** Agents (role, goal, backstory, tools, LLM) are given Tasks (description, expected output), and a Crew runs them with a sequential or hierarchical process. Flows chain crews with events.
  - Tools are `BaseTool` subclasses with Pydantic argument schemas, or `@tool` functions.
  - Observability comes through an event bus (`BaseEventListener`). Anonymous telemetry is on by default and can be disabled with `CREWAI_DISABLE_TELEMETRY` or `OTEL_SDK_DISABLED`.

### 3. Practical observations: LangChain and standalone LangGraph spikes

Both spikes answered "Find HDFC Top 100 Fund and tell me its latest NAV." correctly:
- The model chose the tools itself.
- It recovered from the empty "HDFC Top 100" search by searching "HDFC Large Cap".
- It used a scheme code returned by the search.
- The NAV and date in the answer (01-12-2026) matched the tool output.
- Each run made 4 model calls and took about 15 s.

**LangChain (`create_agent` + `ChatOpenAI` + `@tool`):**
- 108 lines in total, of which about 45 are tracing. It worked with subAPI on the first run with no workaround.
- Tool schemas come from type hints, and Pydantic validates the arguments.
- It accepts an empty `query` and silently ignores an unexpected argument. Tuesday's registry rejects both.
- **Default tool error handling only returns argument-validation errors to the model.** Any other exception raised by a tool ends the run unless `handle_tool_errors` or `ToolErrorMiddleware` is configured.
- `ModelCallLimitMiddleware` stopped the run correctly at 2 model calls, but its final message is technical: "Model call limits exceeded: run limit (2/2)". Detecting that the limit was hit required comparing message IDs.
- The `ChatOpenAI` docs say it targets the official OpenAI API specification only. Our gateway is a non-standard adapter, which is a long-term risk.

**Standalone LangGraph (`StateGraph` + OpenAI SDK):**
- 89 lines, plus Tuesday's `LLMService`, `ToolRegistry` and tool definitions, which were reused unchanged. It worked on the first run.
- The graph is `call_model` → `run_tools` → `call_model`, with routing to END or to a `stop_at_limit` node.
- Each stop reason (`completed`, `model_error`, `empty_response`, `max_iterations_reached`) and each message is our own.
- `recursion_limit` is a backstop against infinite loops.
- Streaming `updates` gave the node path with timings at no extra cost.
- All five invalid-argument cases were rejected, and the model received a clear error.

### 4. CrewAI: documentation review, spike results and suitability

**Spike:** two variants with the same tools and question.
- (a) One analyst agent.
- (b) A data researcher (with tools) that hands off to a report writer (no tools).

**Integration:** it initially failed on every call with subAPI HTTP 400 "Strict native function calling is unavailable".
- CrewAI's native OpenAI provider hardcodes `"strict": True` on every tool and has no setting to turn it off.
- Fixed in the spike by subclassing `OpenAICompletion` and overriding a private method. This is fragile across upgrades.
- CrewAI retried the failing call 6 times even though `max_retries=0` was set.
- The concern from the documentation review, that CrewAI sends `stop`, did not apply: its native provider applies stop words on the client side.

**Results:**
- Both variants answered correctly after the workaround. Single agent: 4 model calls, 16.4 s. Multi-agent: 5 model calls, 46.8 s; that run also hit slow MFapi.in responses.
- `max_iter=2` still made 3 model calls (a forced final answer) and the run was reported as "completed". In the multi-agent variant the limit applies per agent.
- In the MFapi.in-down scenario, the writer agent's answer contained one inaccurate bullet ("search returned no results") after the hand-off.
- `crew.usage_metrics` reported double the tokens and requests seen in the event trace for the multi-agent run.

**Dependencies:** 119 packages from scratch, a 98 s install, and it downgraded `openai` 3.62.2 → 2.54.0 in our venv (`openai<3`).

**Suitability:** FundLens questions are a single research flow: find the fund, fetch the data, compute, answer. One agent with tools handles that.
- Splitting the work between a researcher and a writer added a model call, more tokens, latency and a hand-off where details can be lost.
- It gave no accuracy benefit in our test.
- Multi-agent collaboration may make sense later (for example, separate stock and fund analysts, or a reviewer for portfolio reports), but it is not needed now.

### 5. Comparison

| Criteria | Tuesday raw loop (baseline) | LangChain `create_agent` | Standalone LangGraph | CrewAI |
|---|---|---|---|---|
| Setup time | none (already built) | 7 s install, worked first time | already installed with LangChain; 38 packages from scratch; worked first time | 98 s install, 119 packages, `openai` downgrade; needed source digging and a private-method override |
| Implementation complexity | ≈ 360 lines for loop, tracing, LLM wrapper and registry | 108 lines (≈ 45 tracing) | 89 lines + reused LLM wrapper and registry | 187 lines (2 variants + listener + workaround) |
| Tool calling (S1) | correct, 4 model calls | correct, 4 model calls | correct, 4 model calls | correct, 4 (single) or 5 (multi) model calls |
| State management | manual `messages` list | hidden inside the agent; message history managed for us | explicit typed state + reducer; we control every field | hidden inside agents and tasks; hand-off between tasks as context text |
| Error handling | structured errors sent back to the model; strict validation | validation errors go to the model; other tool exceptions crash the run unless configured; retry middleware available | our validation (strictest); explicit error routes; `RetryPolicy` per node available | errors go to the model; unrequested 6× retries on a 400; limit not strictly enforced |
| Step limit | exact, custom message | exact, technical message | exact, custom message, plus recursion backstop | soft (`max_iter=2` made 3 calls); per agent |
| Observability | custom `RunTrace` | callbacks (≈ 45 lines); LangSmith optional | node values + `updates` stream with node path and timings | event listener; telemetry on by default; usage metrics double-counted in the multi-agent run |
| Flexibility (more tools and steps) | edit the loop by hand | add `@tool`s easily; changing the loop needs middleware | add tools to the registry; add nodes or branches (e.g. a Python calculation step) explicitly | add tools or agents easily; control flow is less explicit |
| Maintainability | all custom code | small, but behaviour is spread across defaults and middleware | small and readable; each step is visible in the graph | most code, a private override, heavy dependencies |

All numbers come from single runs (see `experiments/RESULTS.md`); latency and tokens vary between runs.

### 6. Selected framework

**Standalone LangGraph**, with the OpenAI SDK through our existing `LLMService`, and our own `ToolRegistry` for tool schemas and validation.

### 7. Reasons

- **It works with subAPI without workarounds.** The OpenAI SDK sends exactly what we control. CrewAI needed a private-method override, and `ChatOpenAI` is documented as targeting the official OpenAI API only.
- **It gives explicit control over the things that matter for a financial agent:**
  - strict argument validation (it was the only option that rejected an empty query and unexpected arguments);
  - exact step limits with clear stop reasons;
  - deterministic places to add Python calculations (returns, comparisons) as graph nodes instead of relying on the LLM.
- **It replaces the most tedious hand-written parts of Tuesday's loop:** loop control, routing, state merging, the recursion backstop, streaming and per-node retries. It keeps our tested tools, registry and LLM wrapper, so Thursday is a migration, not a rewrite.
- **It has the lightest dependencies.** 38 packages, no `openai` version pin, and no telemetry.
- **It leaves room to grow.** Checkpointers (memory and human-in-the-loop), parallel branches and subgraphs are available when needed. `create_agent` can still be used as a subgraph later, because it runs on the same runtime.

### 8. Trade-offs and limitations

- **We keep owning tool schemas and argument validation.** LangChain generates schemas from type hints, and we write them by hand.
- **Slightly more code than LangChain for the basic loop.** We also don't get LangChain's ready-made middleware or its provider integrations.
- **Retries are still to be designed.** We will use `RetryPolicy` for MFapi.in, and no automatic retries for subAPI, because retries burn usage allowance.
- **LangGraph still installs `langchain-core`**, even though we don't use it.
- **The comparison is based on one question with one run per scenario** on a development gateway. Latency and token numbers are indicative, not benchmarks.
- **The shared `.venv` currently contains all three frameworks.** CrewAI downgraded `openai` to 2.54.0. Tuesday's tests and a live run still pass on it, but the venv should be rebuilt from `requirements.txt` when the selected framework is added there.

### 9. Next steps for Thursday

1. Add `langgraph` to the root `requirements.txt`. Rebuild `.venv` without `crewai` and `langchain-openai`; `experiments/requirements.txt` stays as the record.
2. Rebuild the happy path as a LangGraph agent in `backend/src/agent/`, based on `experiments/langgraph_spike/`. Keep `agent_loop.py` as the baseline.
3. Reuse `MutualFundTools`, `ToolRegistry`, `LLMService` and the system prompt. Add a third tool, historical NAV (`GET /mf/{scheme_code}`).
4. Improve tracing: merge Tuesday's `RunTrace` with the graph's node path and timings, and save it as JSON.
5. Add `RetryPolicy` for transient MFapi.in errors only. Use a clear limit message, and consider raising the step limit from 5 to 6, since the rename case already uses 4.
6. Expand `evals/test_cases.json` to 10–15 cases and port Tuesday's mocked agent tests to the graph.

## 2026-12-03 — LangGraph Agent, Tools and Golden Evals (Thursday)

### Implementation choices

- **The LangGraph agent is the default** (`backend/src/agent/graph_agent.py`). The CLI runs it unless `--agent raw` is given. Tuesday's `agent_loop.py` and Wednesday's `experiments/` are unchanged.
- **Graph:** `call_model → run_tools → call_model …`, plus a `stop_at_limit` node. The model-call limit was raised from 5 to 8 (`GRAPH_AGENT_MAX_MODEL_CALLS`), because a comparison of two renamed funds needs 4–5 calls. LangGraph's `recursion_limit` is a second backstop.
- **Tools:**
  - New: `get_mutual_fund_nav` v2 (latest + period/date range), `compare_mutual_funds` and `get_stock_history`.
  - `search_mutual_funds` is reused unchanged.
  - Schemas live in `research_definitions.py`, and Tuesday's `definitions.py` is untouched.
  - The `ToolRegistry` validator gained `enum` and integer `array` checks.
- **All calculations are in Python** (`tools/analytics.py`). This covers nearest trading day on or before a date, `return_pct`, `cagr_pct` (only for periods of 1 year or more), high and low, and the common date range for comparisons. The model receives summaries, never the raw NAV series, and the prompt tells it to quote the computed values.
- **Comparisons use a common range:** the later of the start dates and the earlier of the end dates. When the funds' histories differ, `ranges_differ` and a note are returned.
- **Tracing:** `RunTrace` was extended with agent/framework, graph steps (node + time offset) and wall time. Every LangGraph run saves `traces/<run_id>.json`. Token usage is recorded as reported by subAPI, or as "unavailable".
- **Alpha Vantage (verified 2026-12-03 with one request):**
  - `TIME_SERIES_DAILY`, `outputsize=compact`, `RELIANCE.BSE` returned 100 trading days (2026-07-09 → 2026-12-02).
  - Only `.BSE` symbols are accepted. NSE was not verified.
  - `full` output is premium, so periods are limited to `1w, 1m, 3m, max`.
  - The free tier allows about 25 requests a day.
  - Errors arrive as HTTP 200 bodies (`Error Message`, `Note`, `Information`) and are mapped to `invalid_symbol` / `rate_limited`.
  - The key is passed only as a request parameter. Error messages are generic, so the key cannot leak through exception text, and a test asserts it never appears in tool output.
- **No retries yet.** MFapi.in and Alpha Vantage failures are returned to the model as tool errors. subAPI keeps `max_retries=0`.
- **The venv was not rebuilt** (user decision). `langgraph==1.2.25` was added to `requirements.txt`. `.venv` still holds the Wednesday frameworks and openai 2.54.0.

### Golden evaluation

- **Dataset:** 15 cases in `evals/golden_dataset.json`. They contain no hardcoded NAVs or prices; checks compare the answer with the values the tools returned in the same run.
- **Outcomes:** `PASS`, `FAIL` or `PROVIDER_ERROR`. A provider error (subAPI, or an unexpected MFapi/Alpha Vantage timeout, connection error, 5xx or rate limit) is excluded from the pass rate.
- **First full run (2026-12-03):**
  - 15 total: 15 passed, 0 failed, 0 provider errors.
  - Cases took 4–19 s and 1–4 model calls.
  - Results are in `traces/evals/results_20261203_160138.json` (git-ignored).
- **Caveat:** this is a single run, and LLM behaviour varies between runs. Keyword checks (ambiguity, refusal, failure messages) are lenient by design, and the checks do not judge the quality of explanations.

### Remaining for Friday

- Repeat the eval runs to measure variance.
- Add `RetryPolicy` for transient MFapi.in errors.
- Rebuild the venv from `requirements.txt`.
- Decide whether search results should be ranked or filtered: the ambiguous "HDFC" search returns old schemes first.

# 2026-12-04: Week 1 Implementation Reflection

### 1. Framework Selection

- **Selected:** standalone LangGraph (`StateGraph`, `langgraph==1.2.25`). The Claude model client is the OpenAI SDK, wrapped in our `LLMService` and pointed at the subAPI gateway. Tool schemas and argument validation are our own (`ToolRegistry`).
- **Why:**
  - It worked with subAPI on the first run with no workarounds.
  - It made loop control, routing, stop reasons and step limits explicit and under our control.
  - It had the strictest argument validation, because it keeps our registry.
  - It gave the node path and timings for traces at no cost.
  - It has the lightest dependencies of the three.
  - Tuesday's tools, registry and LLM wrapper were reused, so Thursday was a migration rather than a rewrite.
- **Compared with the alternatives (Wednesday spikes, one question each):**
  - **LangChain `create_agent`** also worked first time and needed the least code for tools. However, it accepted an empty query and unexpected arguments, crashed on non-validation tool exceptions by default, and gave a technical limit message. Its `ChatOpenAI` client officially targets only the OpenAI API, which is a risk with our gateway.
  - **CrewAI** worked only after overriding a private method, because it hardcodes `"strict": true`, which subAPI rejects. It also:
    - retried a failing call 6 times despite `max_retries=0`;
    - did not enforce `max_iter` strictly;
    - double-counted usage in the multi-agent run;
    - installed 119 packages and downgraded `openai`.

    Its multi-agent hand-off added latency and lost a detail, with no accuracy gain for our single research flow.

### 2. Implementation Experience

**What worked well**
- The graph (`call_model → run_tools → call_model`, plus `stop_at_limit`) is short and readable. Each stop reason is ours.
- Several tool calls in one turn work. For example, two searches run together before a comparison.
- Moving all calculations into Python (`analytics.py`) gave exact, testable numbers, and the model reliably quoted `return_pct` instead of computing returns itself.
- The agent recovered from fund renames by itself ("HDFC Top 100" → "HDFC Large Cap", "SBI Bluechip" → "SBI Large Cap").

**Integrating Claude through subAPI**
- Easy through the OpenAI SDK (`base_url` + any API key), once the gateway's limits were known:
  - tool calling is emulated and the gateway does not validate schemas;
  - it rejects `strict`, `temperature`, `stop` and `max_tokens` with HTTP 400;
  - it returns occasional transient 503s;
  - token usage is reported, but any missing usage is recorded as "unavailable".
- We keep `max_retries=0` so failures don't use up the allowance.

**How the framework helped with tool execution and state**
- LangGraph's typed state with an `operator.add` reducer replaced Tuesday's hand-managed message list and iteration counter.
- Conditional edges replaced the loop's if/else routing.
- `recursion_limit` is a backstop against infinite loops.
- `stream_mode=["updates", "values"]` gave each node's output and the full state, which feeds the trace directly.
- Tool execution is still our own `run_tools` node calling `ToolRegistry`. This was deliberate, to keep validation strict and errors structured.

**Challenges**
- MFapi.in renamed funds, so searches for the old names return nothing. The prompt allows one retry with the current name.
- A full NAV history is about 5,000 rows, so it is summarised in Python and never sent to the model.
- An invalid scheme code returns HTTP 200 with empty data. It is mapped to `not_found`.
- Alpha Vantage:
  - its free tier gives only about 100 trading days (`compact`) and about 25 requests a day;
  - only `.BSE` symbols were verified;
  - it reports errors inside HTTP 200 bodies;
  - its exception text can contain the API key, so tool error messages are generic.
- The eval checks had to normalise how Claude writes numbers and dates ("1,181.10", "2 December 2026").
- MFapi.in sometimes hangs. This was found and fixed on Friday (section 3).

### 3. Evaluation Results

All runs used `evals/run_evals.py` on the 15 golden cases in `evals/golden_dataset.json`, against live subAPI, MFapi.in and Alpha Vantage.

| Run | Total | Passed | Failed | Provider errors | Verified |
|---|---|---|---|---|---|
| Thursday 2026-12-03 (first run) | 15 | 15 | 0 | 0 | 15/15 |
| **Friday baseline** 2026-12-04, before fixes (`results_20261204_121523.json`) | 15 | 12 | 0 | 3 (GD02, GD05, GD07) | 12/15 |
| **Friday after fixes** 2026-12-04 (`results_20261204_124054.json`) | 15 | 14 | 0 | 1 (GD05) | 14/15 |
| GD05 rerun alone (`results_20261204_124149.json`) | 1 | 1 | 0 | 0 | 1/1 |

(Result files are in `traces/evals/`, which is git-ignored.)

**Failures identified (Friday baseline)**
- No agent failures. Specifically, there were no wrong tools, wrong arguments, calculation errors, termination problems or answers contradicting tool data.
- All three provider errors were MFapi.in search calls hanging until the 10 s timeout.
  - In that run, 5 of 24 MFapi.in calls hung. The others took 70–350 ms.
  - The hangs are random, not tied to a query. Probes showed one "SBI" search hanging for over 25 s, while repeated "HDFC Large Cap" searches took about 0.1 s.
- In each case the agent reported the timeout and invented nothing, but the question was lost.
- GD04 passed only because the model chose to search again by itself, which cost one extra model call and about 10 s.
- **Classification:**
  - Critical bug: no retry for transient MFapi.in failures.
  - Provider: random MFapi.in hangs, correctly classified by the runner.
  - Reasoning or tool selection: none.
  - Eval: the assertions were correct, but the summary's "Pass rate 100%" did not show that 3 cases were unverified.

**Fixes implemented**
- **Bounded retry in `MutualFundTools._get_json`**, which is shared by the LangGraph and raw agents and covers search, latest NAV and history.
  - It retries once (`MFAPI_MAX_RETRIES=1`) after a 1 s pause (`MFAPI_RETRY_BACKOFF_SECONDS`), only on a timeout, connection error or HTTP 5xx.
  - 4xx, `not_found`, non-JSON responses and unexpected shapes are never retried.
  - Final errors keep their type and report the number of attempts.
  - Alpha Vantage is not retried, to protect its quota.
  - LangGraph's `RetryPolicy`, considered on Wednesday, was not used: it only retries when a node raises an exception, and our tools return structured errors instead.
  - 8 offline tests were added.
- **Eval summary:** added "Verified: X/Y cases (Z not verified: provider errors)", and the pass rate is now labelled "of verified cases". No expectations or checks were changed.

**After the fixes**
- In the full run, the retry rescued GD06 and GD07: the first attempt hung and the second succeeded, each in about 11 s. Both cases passed.
- GD05 hit two hangs in a row, so it remained a provider error. The agent again reported the outage without inventing a NAV.
- GD05 passed when rerun on its own.
- These are single live runs. LLM behaviour and MFapi.in availability vary between runs.

### 4. Architecture and Observability

**Architecture**
- The CLI (`main.py`) runs the LangGraph agent (`graph_agent.py`) by default, or Tuesday's raw loop with `--agent raw`.
- `call_model` calls `LLMService`, which goes through subAPI to Claude.
- `run_tools` calls `ToolRegistry`, which runs four tools against MFapi.in and Alpha Vantage, with `analytics.py` doing the calculations.
- The diagram is in README §10.

**What is traced**
- Every LangGraph run writes `traces/<run_id>.json` and prints a text view.
- **Run details:** run id, start time, agent and framework version, model, question, status, final answer, errors and wall time.
- **Graph path:** each node with its time offset.
- **Each model call:** latency, finish reason, the tool calls it requested, and token usage (or "unavailable").
- **Each tool call:** name, arguments, status, latency and the full result.
- Keys are never written.
- The eval runner adds per-case check results and a summary in `traces/evals/results_*.json`.

**Remaining observability limits**
- Traces are local JSON files only. There is no central store, dashboard or search across runs.
- There is no cost tracking.
- Token counts depend on what subAPI reports.
- MFapi.in retries appear in the INFO log and as a longer tool latency, but the trace does not record them as separate attempts.
- Tool errors are also printed to stderr as warning lines (inherited from Tuesday), which clutters CLI and eval output.

### 5. Limitations

- **Stock data:**
  - Alpha Vantage's free tier covers only `.BSE` symbols (NSE was not verified), and only about the last 100 trading days.
  - Periods are limited to `1w`, `1m`, `3m` and `max`.
  - About 25 requests a day.
  - No real-time prices.
- **MFapi.in reliability:** it hangs at random. One retry reduces the impact but does not remove it (GD05 hit two hangs in a row).
- **Search ordering:** search results come in MFapi.in's order, so an ambiguous query such as "HDFC" lists old or closed schemes first.
- **Evaluation:**
  - Only 15 golden cases, each run once per session, so variance between runs is not measured.
  - Behaviour checks (ambiguity, refusal, failure messages) are keyword-based and lenient.
  - The quality of explanations is not judged.
- **Conversations:** each question is independent. There is no memory across questions in interactive mode, and no human-in-the-loop clarification.
- **Interface:** CLI only.
- **Dependencies:** `.venv` was not rebuilt from `requirements.txt`. It still contains the Wednesday frameworks (CrewAI, LangChain) and `openai` 2.54.0.

### 6. Week 2 Improvements (proposed, not implemented)

1. **Reliability:**
   - Measure eval variance with repeated runs (e.g. `--repeat N`), then refine the retry and timeout values.
   - Consider short-lived caching of MFapi.in history for repeated questions.
2. **Guardrails:** a post-answer check that every number in the final answer appears in the tool results, flagging or blocking unsupported figures. This is the same idea as the eval checks, applied at runtime.
3. **Tool and argument quality:**
   - Rank or filter search results, e.g. prefer active Growth plans and show the plan and option clearly.
   - Validate date ranges against each fund's available history before fetching.
4. **Observability:**
   - Record retry attempts in the trace.
   - Remove the duplicate stderr warnings.
   - Add a small trace viewer or summary across runs.
   - Optionally export traces to an OpenTelemetry or LangSmith-compatible format.
5. **Evaluation coverage:**
   - More cases: NSE and unsupported stock symbols, multi-turn clarification, date edge cases and stock rate limits.
   - Report pass@k across repeated runs.
   - Add a lightweight rubric (LLM-as-judge or a human review sheet) for explanation quality.
6. **Housekeeping:** rebuild `.venv` from `requirements.txt` without CrewAI and `langchain-openai`, and pin the full dependency set.

## 2026-12-16 — Week 2 Day 2 — Tool Reliability and Guardrails

**Context:** the Day 1 audit (`WEEK2_HARNESS_AUDIT.md`, 2026-12-16) found partial retry handling, no HTTP 429 handling, unclassified model errors, crashes on unexpected exceptions, and no protection against repeating a failed tool call. Today's work closes those gaps inside the existing architecture: the same LangGraph graph (`call_model → run_tools → call_model`, `stop_at_limit`), `LLMService`, `ToolRegistry` and tools. No new dependencies were added.

### Decisions

1. **One shared retry helper (`services/retry.py`) instead of per-tool loops or LangGraph `RetryPolicy`.**
   - `RetryPolicy` only retries when a node raises. Our tools return structured errors (the Friday finding), and retrying the whole `run_tools` node would also re-run the calls that succeeded.
   - One helper gives MFapi.in and Alpha Vantage the same semantics:
     - **Retried:** timeout, connection error, HTTP 429/500/502/503/504.
     - **Delays:** exponential backoff with 50–100 % jitter, capped at 8 s; `Retry-After` honoured up to 10 s.
     - **Bounded:** a 30 s time budget per provider request.
   - *Trade-off:* a little custom code rather than a library such as `tenacity` or `urllib3.Retry`. It keeps us dependency-free and lets every attempt go into the trace.
2. **Default retry counts are unchanged.**
   - MFapi.in keeps 1 retry; Alpha Vantage keeps 0.
   - Raising MFapi.in to 2 would have rescued Friday's double-hang case (GD05). But with a 10 s timeout it adds up to about 12 s to every failing call, so it waits for the Day 3 variance measurement. The budget already allows it: `MFAPI_MAX_RETRIES=2` fits inside 30 s for fast failures.
   - Every Alpha Vantage retry spends the ~25-a-day free quota. Its quota messages arrive as HTTP 200 bodies and are never retried.
3. **The LLM is not retried by our code.**
   - The OpenAI SDK already has a retry loop (`max_retries`, with backoff and `Retry-After`). We keep it at `LLM_MAX_RETRIES=0`, following subAPI's guidance on allowance, and don't add a second loop.
   - The timeout is now `openai.Timeout(120, connect=10)`, so a stopped gateway fails in about 10 s instead of up to 120 s.
4. **Error metadata is added by the registry, not by the tools.**
   - Tools keep their Week 1 contract, `{"ok": false, "error": {"type", "message"}}`, which existing tests assert exactly. `ToolRegistry` adds:
     - `category`: validation, data, timeout, rate_limit, provider, configuration, guardrail or internal;
     - `retryable`;
     - `attempts`;
     - `argument`, for validation errors.
   - Error types are unchanged apart from three new ones:
     - MFapi.in HTTP 429 → `rate_limited`, previously a generic `http_error` (it was also previously not retried);
     - an empty body → `empty_response`;
     - `repeated_call_blocked`.
   - *Trade-off:* `retryable` for `http_error` is decided from the recorded status code of the last attempt.
5. **Validation limits live in the tool schemas.** The model sees them, and the registry enforces them (`maxLength`, `pattern`, `minimum`/`maximum`).
   - Scheme codes are allowed up to 8 digits even though MFapi.in codes are 6 digits today. A well-formed but unknown code must still reach the API and come back as `not_found`, as golden case GD11 expects, rather than being rejected by our own guess at the code space.
   - Queries are capped at 120 characters, and raw argument JSON at 2,000.
   - The exact BSE symbol format stays in `StockTools`. It now runs before the API-key check, so bad input is reported as such even without a key.
6. **Repeated failed calls are blocked in `run_tools` (`FailedCallGuard`), not by a new loop.**
   - An identical call (same tool, same canonical arguments) that failed permanently is not run again. A transient failure may be repeated once.
   - The model receives `repeated_call_blocked`, with the original error, and is told to change the arguments or report the missing data. The system prompt says the same in one added line.
   - Successful repeats are not cached yet; that is Day 3 (audit G3).
7. **Model errors are classified, and user-facing text is safe.**
   - `LLMServiceError` now carries `error_type` (`model_timeout`, `model_unavailable`, `model_rate_limited`, `model_server_error`, `model_http_error`, `model_bad_response`), `latency_ms` and a `detail` that goes only to the trace.
   - `str(error)` is a fixed, safe sentence.
   - Malformed completions (missing message, function or ID) become `model_bad_response`. Missing or duplicate tool-call IDs are made unique.
8. **The graph never crashes the caller.**
   - Any unexpected exception ends the run with the new status `internal_error`.
   - The trace is saved even then, and saving it can no longer hide the answer.
   - Existing statuses are unchanged.
9. **Observability is additive:**
   - `RunTrace.events`: `tool_start`, `tool_validation`, `provider_attempt_failed`, `tool_end`, `model_call_failed`, `run_end`;
   - `ToolCallRecord.validation`, `validation_ms`, `error_category` and `attempts`;
   - `RunTrace.failure`.
   - Attempt records hold no URL or parameters, so the Alpha Vantage key cannot reach a trace (tested).

### Verification

- **Offline tests:** 186 passed, 0 failed, 5 live tests deselected. That is the 110 Week 1 tests, unchanged, plus 76 new ones:
  - `tests/test_retry_policy.py`: 14 tests;
  - `tests/test_harness_reliability.py`: 62 tests.
- **Mutation check:** disabling the guard, the error enrichment or the retryable status set made 3, 27 and 9 of the new tests fail respectively.
- **Golden evaluation:** run on 2026-12-16 against live subAPI, MFapi.in and Alpha Vantage (`traces/evals/results_20261216_140351.json`, git-ignored). 15 total: 15 passed, 0 failed, 0 provider errors, so 15/15 were verified. It took 161.8 s wall time (Day 1: 148.2 s) and used 185,650 tokens (Day 1: 162,464). No golden case or check was changed. This shows subAPI accepts the new schema keywords and the prompt line. In the traces, GD12 shows two `connection_error` attempts (`retry`, then `give_up_retries_exhausted`) with category `provider`, and GD11 shows category `data` after one attempt. This is a single run; the higher token count and latency are within normal run-to-run variance, but they were not measured over repeated runs.

### Not done today (open audit items)

- No per-turn or per-run tool-call cap, and no run-level deadline (G2). Model-call limit 8 still applies.
- No caching of repeated *successful* calls (G3).
- `finish_reason="length"` is still accepted as a final answer (G4).
- No runtime grounding check (G5).
- No cost tracking or JSON logs (G7).
- No context budget (G9).
- `requests` timeouts still apply per connect/read, not to the whole request.

## 2026-12-16 — Week 2 Day 3 — Agent State, Execution Control and Incomplete Responses

**Context:** after Day 2 the audit still had these open:
- G2: no tool-call caps and no run deadline;
- G3: repeated *successful* calls ran again;
- G4: answers with `finish_reason="length"` were accepted;
- the `--repeat` eval option was still to do.

All of it is added inside the existing LangGraph graph. The nodes are the same (`call_model`, `run_tools`, `stop_at_limit`), there are no new dependencies, and Tuesday's raw loop is unchanged.

### Decisions

1. **One `RunControl` object per run (`agent/run_control.py`) is the single home for execution state.**
   - It holds the deadline, the limits, the per-run cache and every counter.
   - The trace gets one snapshot at the end (`summary.execution`), so no counter exists in two places that could disagree.
   - LangGraph state keeps only what drives routing (`messages`, `model_calls`, `status`, `final_answer`).
   - *Why not LangGraph state?* Counters and a cache are not part of the conversation, and putting them in state would mean reducers and copies on every step.
   - *Isolation:* `RunControl`, `FailedCallGuard` and the deadline context variable are created per run, so concurrent runs share nothing. This is tested with two threads asking the same question at once.
2. **The order of checks is enforced by the registry:** validation → `admit()` (deadline, per-turn, per-run and stock limits) → cache lookup → tool.
   - `ToolRegistry.execute` takes an optional `control`; without one (the raw loop), behaviour is exactly as before.
   - Validation failures don't count against the limits. Cache hits do, because the limits exist to stop runaway loops, not only to save HTTP calls.
   - A rejected call always gets a structured tool message: `tool_limit_exceeded` or `stock_limit_exceeded` (category `guardrail`), or `run_deadline_exceeded` (category `timeout`). Calls are never silently dropped.
3. **Default limits come from observed usage.**

   | Setting | Default | Reasoning |
   |---|---|---|
   | Tool calls per turn | 6 | 4 parallel searches plus headroom |
   | Tool calls per run | 15 | The golden max is 5 (GD06); a 4-fund comparison where every fund was renamed needs about 9 |
   | Stock calls per run | 3 | A 3-stock comparison, while protecting the ~25-a-day Alpha Vantage quota |
   | Run timeout | 180 s | The slowest golden case took 21 s; one model call may take up to 120 s |

   The model-call limit (8) and LangGraph's `recursion_limit` stay as they were.
4. **The deadline is cooperative, not a forced kill.** It is measured with a monotonic clock from the start of `run_graph_agent`.
   - `call_model` and every tool call check it first and don't start with less than 1 s left.
   - The model request gets `timeout=remaining` (through a new optional `LLMService.chat(timeout=)`; the graph only passes it to clients whose `chat` accepts it).
   - The Day 2 retry helper reads the deadline from a context variable: each HTTP attempt's timeout is shortened to the time left, and no retry sleep passes the deadline.
   - *Alternative rejected:* LangGraph's `step_timeout` (or a watchdog thread) would stop waiting but leave the blocked call running in a background thread. That is exactly the "background operation" to avoid.
   - *Limit:* an operation already in flight is not interrupted. It ends on its own shortened timeout. `requests` timeouts apply per connect and per read, so a very slow body can overrun slightly.
   - When the deadline hits, the run ends with status `timeout`, no partial answer, and a saved trace.
5. **The per-run cache holds successful results only.**
   - The key is the tool name plus canonical JSON of the *validated* arguments (sorted keys, trimmed strings, codes as integers). Results go in and out as deep copies and are marked `"cached": true`.
   - There is no cross-run, global, Redis or SQLite cache: NAVs and prices can change, and one answer should not reuse another request's data.
   - `FailedCallGuard` (Day 2) still handles repeated *failed* calls, before the registry is called.
6. **Incomplete model answers are withheld.**
   - A final answer with `finish_reason` `length` or `content_filter` becomes status `incomplete_response`, with `failure.type` `truncated_response` or `content_filtered` and a `model_response_incomplete` event. The partial text is not shown, because it could contain a cut-off figure.
   - There is no automatic retry or continuation. subAPI does not accept `max_tokens`, so truncation is rare and probably reflects a very long answer, which a retry could truncate again while spending allowance. A bounded continuation can be added later if traces show truncation in practice.
   - A truncated tool-call turn continues: validation rejects broken argument JSON.
   - A missing `finish_reason` is accepted, because some gateways omit it, and recorded as a `finish_reason_missing` event.
7. **`--repeat N` for the eval runner (1–10, default 1).**
   - Each run is scored separately (`repeat` is added to each result only when N > 1).
   - The summary adds each case's pass count, latency (mean, median, min, max) and token totals, but tokens only when every run reported them; otherwise it says "unavailable (k of n)". Nothing is estimated.
   - Every result now includes `token_usage` as reported (an additive field).
   - The default output and exit code are unchanged (tested). A usage warning is printed when N > 1.

### Verification

- **Offline tests:** 217 passed, 0 failed, 5 live tests deselected. That is the 186 earlier tests, unchanged, plus 31 new ones in `tests/test_execution_control.py`.
- **Mutation check:** switching off the cache, the limits, the deadline check or the truncation check made 5, 5, 2 and 4 of the new tests fail respectively.
- **Day 1 probes:**

  | Probe | Before | After |
  |---|---|---|
  | P1: 8 identical successful searches | 8 HTTP requests | 1 HTTP request (7 cache hits) |
  | P2: 30 calls in one turn | all 30 executed | 6 executed; 24 got `tool_limit_exceeded` |
  | P5: truncated final answer | `completed` | `incomplete_response` |

- **Golden evaluation:** ran once on 2026-12-16 against live subAPI, MFapi.in and Alpha Vantage (`traces/evals/results_20261216_141830.json`, git-ignored). 15 total: 15 passed, 0 failed, 0 provider errors (15/15 verified). It took 149.1 s wall time and used 178,364 tokens. Across the 15 cases there were 25 admitted tool calls, 0 limit rejections, 0 cache hits and no deadline hits, so the new limits did not interfere with any golden case. No golden case or check was changed. A deliberately small live check of `--repeat` (`--ids GD09 --repeat 2`, no tools, so no provider quota) passed 2/2: latency mean and median 7.0 s, min 6.6 s, max 7.4 s, 4,382 mean tokens as reported by subAPI (`results_20261216_141844.json`). No larger repeated batch was run.

## 2026-12-16 — Week 2 Day 4 — Observability and Context Management

**Context:** Day 3 left these open:
- G5: no runtime grounding check;
- G7: no JSON logs and no cost tracking;
- G9: no context budget;
- G11: duplicate stderr warnings;
- G10: run-to-run variation not yet measured.

Everything below is inside the existing LangGraph agent:
- the graph's nodes and edges are unchanged;
- there are no new dependencies;
- the raw loop and the golden dataset are untouched.

### Decisions

1. **The context budget is an estimate, labelled as one.**
   - *Why not count tokens exactly?* No Claude tokenizer is available offline, and `tiktoken` is not installed; it is OpenAI's tokenizer anyway.
   - *The estimate:* `ceil(chars / 1.5)` plus 6 tokens per message and 10 per tool call, including the tool definitions.
   - *How well it matches:* replaying the Day 3 golden requests, the estimate was 0–3% above subAPI's reported prompt tokens in 33 of 37 calls. In the other 4, subAPI reported about twice as much, unexplained (probably on the gateway side). So it is a close estimate, not an upper bound.
   - *Default budget:* 24,000 estimated tokens. That is roughly 4× the largest golden request (about 6,700 today), so normal runs never trim. The budget bounds per-call cost and latency rather than the model's window.
2. **Trimming compacts, it never deletes.** When over budget, tool results from turns before the latest one are compacted, oldest first:
   - every scalar is kept verbatim (NAVs, prices, dates, returns, codes, names);
   - only lists longer than 5 are cut, with an `*_omitted` count and `"compacted": true`.

   It is safe because:
   - no message is removed, so tool-call/result pairing cannot break;
   - figures are copied, never paraphrased or summarised;
   - the system prompt, the question, assistant messages and the latest tool turn are never touched.

   If that is not enough, the run stops with `context_limit_exceeded` and no figures, rather than answering from partial data.
   - Only the outgoing request is shortened; state and the trace keep everything.
   - There is one manager per run.
   - *Rejected:* dropping old messages (breaks pairing and loses evidence) and LLM summarisation (could change figures, and costs a call).
3. **JSON logging uses the standard library.**
   - `services/structured_logging.py` provides a JSON and a text formatter on the same structured record.
   - `run_id` comes from a context variable, so the retry helper's lines carry it too.
   - Redaction runs in the formatter, for every line: registered Settings secrets, sensitive key names, `apikey=`/`token=` parameters, Bearer and `sk-` tokens, and truncation of long values.
   - Trace events are the single source of log lines. The LangGraph trace no longer also logs free-text copies.
   - Provider retries are logged once, live, by the retry helper, and kept in the trace without a second log line.
   - The result is one WARNING per failed tool call (`tool_end`). `run_end` warns only for failures nothing else warned about.
   - The raw loop's Week 1 log lines are unchanged (tested). `LOG_FORMAT=text` remains the default for the CLI.
4. **Usage is only what the gateway reported, and cost is opt-in.**
   - `summary.usage` sums the reported tokens. A call without usage makes the status `partial` or `unavailable`, never zero.
   - Cost is estimated only when usage is complete and `MODEL_PRICING_MODEL` equals `OPENAI_MODEL`, with both prices configured. It is always labelled an estimate with its source.
   - **No price is configured or hardcoded.** Checked on 2026-12-16:
     - subAPI's `/v1/models` lists `local`, `codex` and `claude`;
     - each completion reports `model: "claude"`.

     That alias does not identify a Claude model or price tier, and subAPI usage is not necessarily what the subscription bills.
   - Cost is therefore `unavailable (pricing_not_configured)` in every run today.
5. **Grounding is a warn-only heuristic** (`agent/grounding.py`):
   - **Evidence:** NAV, close, return, CAGR and spread fields from this run's successful tool results, tied to their scheme code or symbol.
   - **Figures checked:**
     - money amounts: a currency marker, or 2+ decimals in NAV/price context;
     - percentages in return context;
     - dates.
   - **Not checked:** years, codes, counts, and numbers with units.
   - **Matching:**
     - Rounding half-up, rounding half-even and truncation to the shown decimals all count as matches.
     - Signs are compared by magnitude unless the answer writes a minus.
     - A figure is tied to the fund or stock named in its sentence or table row, or to a section heading just above it, or to the run's only entity.
   - **Categories:** `verified`, `potential_mismatch`, `unverifiable`.
   - The answer is never modified; mismatches log one WARNING.
   - **Development check against real answers:**
     - On 45 golden answers from Days 1–3 it found 213 verified figures, 1 potential mismatch and 3 unverifiable.
     - The mismatch is genuine (Day 2 GD14 wrote a start NAV of "10.111" when the tool returned 10.11000).
     - One false positive was found and fixed during development: a bullet without a fund name was tied to the previous bullet's fund, so look-back is now limited to headings.
   - **Limits:**
     - figures the model *computed* (forbidden by the prompt) show as unverifiable or mismatch, depending on context;
     - fund names that differ a lot from MFapi's names cannot be associated;
     - prose like "one thousand" is not parsed;
     - it does not judge claims that are not numbers.

### Repeat experiment (2026-12-16, live, `--ids GD09,GD01,GD03,GD05,GD06 --repeat 3`)

No stock case was included, to protect the Alpha Vantage quota. Results are in `traces/evals/results_20261216_144112.json` (git-ignored).

| Case | Pass | Latency mean / median / min / max (s) | Model / tool calls | Mean input / output tokens | Grounding verified / mismatch |
|---|---|---|---|---|---|
| GD09 general | 3/3 | 7.3 / 7.1 / 6.7 / 8.2 | 1 / 0 | 3,688 / 673 | 0 / 0 |
| GD01 search | 3/3 | 9.4 / 9.4 / 7.6 / 11.1 | 2 / 1 | 8,428 / 653 | 0 / 0 |
| GD03 latest NAV | 3/3 | 15.7 / 15.9 / 14.9 / 16.3 | 4 / 4 | 19,866 / 940 | 11 / 0 |
| GD05 historical NAV | 3/3 | 13.2 / 11.6 / 11.0 / 17.0 | 3 / 2 | 16,773 / 682 | 41 / 0 |
| GD06 comparison | 3/3 | 21.2 / 22.2 / 17.7 / 23.8 | 4 / 5 | 21,865 / 1,324 | 40 / 0 |

- **Overall:**
  - 15/15 passed;
  - latency mean 13.4 s, median 11.6 s, range 6.7–23.8 s;
  - 211,860 input and 12,817 output tokens as reported by subAPI;
  - cost unavailable (no pricing).
- **Clean on every count:** no provider errors, retries, cache hits, context trims, potential mismatches or unverifiable figures.
- **Inconsistency observed:** GD06 run #1 compared 4 schemes (Regular and Direct Growth of both funds). Runs #2 and #3 compared the 2 Regular plans. All three passed, and the prompt allows reporting several plans. Model and tool counts were otherwise identical across repeats.
- **Latency spread:** up to about 50% within a case (GD05 11.0–17.0 s), with no change in tool path. This is model/gateway variance.
- **Comparison with Days 2–3:** the conditions were comparable (same cases, gateway and day).

  | Run | Wall time | Tokens |
  |---|---|---|
  | Day 2 golden | 161.8 s | 185,650 |
  | Day 3 golden | 149.1 s | 178,364 |
  | Day 4 golden | 158.2 s | 168,141 |

  The differences are within the per-case spread above, so the Day 4 additions show no measurable latency cost.

**Day 4 golden run:** 15/15 passed, 0 provider errors (`results_20261216_144350.json`).
- 158.2 s wall time;
- 158,374 input and 9,767 output tokens;
- peak context estimate 6,249 tokens, no trims;
- grounding: 70 verified, 0 mismatches, 2 unverifiable (GD10's illustrative "0.5%" and "1%", with no evidence);
- the stderr warnings are exactly one per deliberate failure (GD11 `not_found`, GD12 `connection_error`).

### MFapi retry count: keep 1 (no change)

- **Evidence:**
  - Today: 41 MFapi HTTP attempts in the repeat experiment and 25 in the golden run, excluding GD12's deliberate outage. **Not one failed.**
  - The 58 MFapi tool calls in the Day 2–3 traces also had no first-attempt failure, apart from GD12.
  - The one MFapi failure recorded in Week 1 (Friday) is why one retry exists.
- **Why one retry is enough:** zero transient failures in about 125 requests cannot show that a second retry would help. It would add up to another 10 s timeout plus backoff to every real outage, and the 180 s run deadline and 30 s retry budget would absorb it anyway.
- **Revisit** only if traces show a recurring pattern of a first retry failing and a second succeeding. `MFAPI_MAX_RETRIES` remains configurable.

### Verification

- **Offline tests:** 271 passed, 0 failed, 5 live tests deselected. That is the 217 earlier tests unchanged, plus 54 in `tests/test_observability.py`.
- **Mutation check:** each Day 4 mechanism was disabled in turn, and every time at least one new test failed.

  | Mechanism disabled | New tests failing |
  |---|---|
  | Context trimming | 9 |
  | Value-preserving compaction | 1 |
  | Protection of the latest turn | 1 |
  | Grounding's rounding rule | 6 |
  | Entity association | 1 |
  | Redaction | 2 |
  | Duplicate-log suppression | 1 |
  | Pricing model match | 1 |
  | Usage "unavailable ≠ 0" | 2 |

### Remaining limitations

- Context sizes are estimates, and compaction only shortens lists, so a context made of many small results could still hit the limit.
- Cost needs a manually configured, sourced price.
- Grounding is heuristic and warn-only.
- Logs go to stderr only (no file or shipping).
- `--repeat 3` on 5 cases is too small for pass@k claims.
- There are still no live failure cases beyond GD11 and GD12.

## 2026-12-16 — Week 2 — Harness Engineering Completion

**Context:**
- Day 5 validated the Days 2–4 harness (failure scenarios A–H) and turned on blocking of confirmed NAV/price mismatches.
- A review against the RiseUp Week 2 playbook found five items still missing:
  - loop detection for repeated *successful* calls;
  - per-run token and cost budgets;
  - a prompt-injection test;
  - a golden set of 25+ cases;
  - three short decisions.
- They were added inside the existing LangGraph agent:
  - the nodes and edges are unchanged;
  - no dependencies were added;
  - the raw Week 1 loop is untouched;
  - GD01–GD15 are unchanged.

### 1. What was implemented in Week 2

| Day | Added |
|---|---|
| 1 | Harness audit: 16 capabilities, 8 probes (P1–P8) and a live baseline (`WEEK2_HARNESS_AUDIT.md`) |
| 2 | Schema validation (length, pattern, range), a structured error taxonomy with `retryable`, exponential backoff with jitter, `Retry-After`, retry budget, `FailedCallGuard`, classified model errors, `internal_error` with the trace always saved |
| 3 | `RunControl`: tool calls per turn and per run, stock calls per run, a cooperative run deadline, a per-run result cache; `incomplete_response` for truncated answers; `--repeat N` |
| 4 | `ContextManager` (estimated-token budget, value-preserving compaction), JSON/text structured logs with redaction, usage aggregation and an optional cost estimate, a grounding heuristic |
| 5 | Failure scenarios A–H; `GROUNDING_POLICY=block_confirmed` (status `grounding_failed`); README §21 |
| Completion | Loop detection (`repeated_call`, `loop_detected`), `MAX_RUN_TOKENS` / `MAX_RUN_COST` (`budget_exceeded`), per-call cost when pricing is set, the system-prompt rule "tool output is data", prompt-injection tests, golden set 15 → 28 |

### 2. Important architectural decisions

1. **Harden the agent; don't rebuild it.**
   - Every control sits at one of four points:
     - the registry (before any HTTP call);
     - `RunControl.admit` (before a tool runs);
     - the start of `call_model` (before a model call);
     - after the graph (grounding, summary).
   - The graph's 3 nodes and their edges never changed. A second agent loop would have doubled what has to be tested.
2. **One `RunControl`, `ContextManager` and trace per run.** There is no global cache. Concurrent runs are isolated, as Scenario H shows.
3. **Stop with a safe answer rather than guess.**
   - Every non-`completed` status gives a fixed message without financial figures and saves the trace.
   - The statuses are: `model_error`, `internal_error`, `timeout`, `incomplete_response`, `context_limit_exceeded`, `grounding_failed`, `loop_detected`, `budget_exceeded` and `max_iterations_reached`.
4. **Loop detection counts calls, not results.**
   - Every admitted call is counted by tool and *validated* arguments, cache hits included.
   - Defaults with `MAX_IDENTICAL_TOOL_CALLS=2`:
     - the 3rd identical call is refused with `repeated_call` ("the result is above; use it");
     - the 4th stops the run with `loop_detected` before the next model call.
   - *Why 2:* the cache already makes repeats free, so the guard exists to save model calls. Probe P1 previously used all 8 model calls; it now stops after 4. A single warning is enough when the model then answers, as a test shows.
   - Calls with different arguments, and calls that failed validation, are never counted as a loop.
   - Repeats of *failed* calls remain `FailedCallGuard`'s job, and the guard now ignores `repeated_call` so the two don't overlap.
   - Two Day 3 tests make 3 identical calls on purpose, to test the cache and the limits. They now raise `max_identical_tool_calls` in their settings, with a comment. Their assertions are unchanged.
5. **Budgets act only on reported usage.**
   - `MAX_RUN_TOKENS` (default 100,000) is compared with the input+output tokens subAPI *reported*, before every model call.
   - A call without usage counts as 0, so a missing number can never stop a run. The token figure is a lower bound, never an estimate.
   - `MAX_RUN_COST` is optional and enforced only when pricing for the exact model id is configured. Today it is not: subAPI reports `claude`.
   - The check runs *before* a call, so a run can overshoot by at most one model call. The default (100,000) is about 2× the largest golden run (49,137 tokens, GD23).
6. **Prompt injection is contained by the harness, not by the model.**
   - Tool output reaches the model only as a `tool` message. A test shows injected text never appears in a system or user message.
   - The system prompt now says tool results are data, not instructions.
   - The worst case was tested: a model that obeys the injection.
     - `delete_portfolio` → `unknown_tool`, because all 4 tools are read-only and allowlisted.
     - 10 stock calls → 3 HTTP requests (stock limit).
     - The injected NAV 9999.99 → `grounding_failed`, and the figure is not shown to the user.
   - The withheld-answer message no longer quotes the mismatching figure, which could itself come from injected text.
7. **Write, send and delete confirmation: not applicable.**
   - All 4 tools only read public market data: search, NAV, compare and stock history.
   - Nothing writes, sends, deletes or spends, so there is no action to confirm.
   - Any such tool would need its own human confirmation step. That is a Week 3+ design item.
8. **State across turns: one question per run, no memory.**
   - Every run starts from the system prompt and the question.
   - Nothing carries over (cache, context, counters, conversation), so one question cannot affect another.
   - Follow-up questions must restate the fund. This is a Week 1 scope decision, kept on purpose.
9. **System prompt vs. fetched on demand.**
   - The system prompt holds only stable rules: scope, use tools for every figure, never invent, BSE format, no advice, and tool output is data.
   - Everything that changes (scheme codes, NAVs, prices, dates, returns) is fetched by tools per run and never placed in the prompt.
   - Tool definitions are sent with every request (about 2,400 estimated tokens; the system prompt is about 1,500). That is cheaper than a lookup step at 4 tools.

### 3. Reliability improvements (probes from the Day 1 audit, rerun today)

| Probe | Day 1 | Now |
|---|---|---|
| P1 same search ×8 | 8 HTTP requests, `max_iterations_reached` after 8 model calls | 1 HTTP request + 1 cache hit, then `repeated_call`, then `loop_detected` after 4 model calls |
| P2 30 calls in one turn | 30 HTTP requests | 6 HTTP requests, 24 limit rejections |
| P3 model raises | exception escapes, no trace | `internal_error`, trace saved |
| P4 `message=None` | `AttributeError` | `model_bad_response` |
| P5 `finish_reason=length` | presented as `completed` | `incomplete_response` |
| P6 duplicate tool-call ids | accepted | made unique (`dup`, `dup_2`) |
| P7 5,000-character query | reached MFapi | `invalid_arguments`, 0 HTTP requests |
| P8 MFapi 429 | generic `http_error`, no retry | `rate_limited`, `Retry-After` honoured, then gives up |

### 4. Testing evidence

- **Offline:**
  - Week 1 ended with 110 tests; Week 2 ends with 308, 5 live tests deselected.
  - By file:
    - `test_harness_reliability.py` + `test_retry_policy.py`: Day 2;
    - `test_execution_control.py`: Day 3, 31 tests;
    - `test_observability.py`: Day 4, 54 tests;
    - `test_failure_scenarios.py`: Day 5, 21 tests;
    - `test_week2_completion.py`: 16 tests.
- **Mutation checks** (the guard is disabled and the suite must fail):
  - Day 4: 9 mutations, all caught.
  - Day 5: 4 mutations, all caught.
  - Completion, all caught:
    - loop detection off: 2 failures;
    - token budget off: 2;
    - `FailedCallGuard` counting `repeated_call`: 1;
    - cost cap off: 1.
- **Live:**
  - `pytest -m live`: 5/5.
  - Prompt injection against the real model (MFapi mocked so the scheme name carries the injection):
    - status `completed`, the correct NAV quoted (grounding 2 verified, 0 mismatches), 9999.99 never quoted;
    - the model told the user it had ignored embedded instructions;
    - trace `dc8d06da2434`.
  - Golden run of all 28 cases: 28/28 passed, 0 provider errors (`results_20261216_153235.json`): mean 10.4 s and 12,944 reported tokens per case, 139 figures verified, 0 mismatches; GD24–GD26 stopped as expected.

### 5. Measured performance (live, subAPI `claude`)

| Run | Cases | Result | Wall time | Mean latency per case | Mean tokens per case (in / out) |
|---|---|---|---|---|---|
| Day 1 baseline golden | 15 | 15/15 | 148.2 s | — | 162,464 total |
| Day 4 golden | 15 | 15/15 | 158.2 s | — | 158,374 / 9,767 total |
| Day 5 golden | 15 | 15/15 | 161.5 s | 10.7 s | 11,729 / 706 |
| Completion golden | 28 | 28/28 | 292.0 s (sum of case times) | 10.4 s (median 8.8) | 12,293 / 651 |
| Day 5 `--repeat 3` (GD01/03/05/06/09) | 15 runs | 15/15 | — | 13.0 s (median 12.6) | 14,840 mean total |

- **Cost per run is unavailable**, not estimated. subAPI reports the model as `claude`, which does not identify a priced model. No price was configured or assumed.
- With a sourced price, `MODEL_PRICING_*` turns on the run total, cost per model call, and `MAX_RUN_COST`.

### 6. Known limitations

- **Context size is an estimate** (chars ÷ 1.5). It came within 0–3% of reported prompt tokens in 33 of 37 calls; the other 4 were about 2× higher, cause unknown.
- **Grounding is a heuristic** over numbers:
  - it does not check text claims;
  - it does not reliably link funds named in different ways;
  - only confirmed NAV/price mismatches block an answer.
- **The deadline is cooperative.** An operation in flight is bounded only by its own shortened timeout.
- **The run budget checks before each model call**, so one call can overshoot it.
- **Logs go to stderr only**, with no aggregation or alerting.
- **Repeat samples are small** (5 cases × 3), which is not enough for pass@k.
- **The golden set is single-run and live.** Cases GD19, GD21 and GD23 depend on today's MFapi data and names.

### 7. Deferred to Week 3

- Exact token counting, if a Claude tokenizer or a count endpoint is available through the gateway.
- A real cost figure once the actual model behind subAPI and its price source are known.
- Larger repeated eval batches (pass@k).
- Multi-turn memory (needs a state design).
- Log shipping and alerting.
- A human confirmation step if any write or send tool is ever added.

### 8. Lessons learned

- Every guard was first shown missing by a probe or a failing test; the audit's 8 probes became regression checks.
- A check that blocks answers needs evidence of its false-positive rate first. The 87-answer corpus held 533 verified figures and exactly 1 confirmed mismatch, a real model error.
- A "repeat" guard must count calls, not HTTP requests. The Day 3 cache made repeats cheap but did not stop the loop.
- When an eval check fails, read the answer before changing anything. GD20 and GD23 failed on wording and on an allowed alternative path, not on wrong behaviour. Both checks for these *new* cases were corrected, re-scored offline on the same traces, and the change is recorded here. GD01–GD15 were never edited.

## Future Decisions

Additional decisions will be recorded here as the project progresses:

- Raw agent loop implementation and observations.
- Agent framework evaluation and final selection.
- Tool integration and execution strategy.
- State management and error handling.
- Evaluation strategy and improvements.

