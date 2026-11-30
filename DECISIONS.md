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

## Future Decisions

Additional decisions will be recorded here as the project progresses:

- Raw agent loop implementation and observations.
- Agent framework evaluation and final selection.
- Tool integration and execution strategy.
- State management and error handling.
- Evaluation strategy and improvements.

