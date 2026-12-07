# AI-Powered Stock Market and Mutual Fund Research Agent

## 1. Problem Statement

### Overview

Investors and financial researchers often need to collect information from multiple sources to understand stock market performance and mutual fund performance. Retrieving financial data, comparing historical performance, and calculating investment metrics manually can be time-consuming.

The goal of this project is to build an AI-powered research agent that accepts natural-language questions, identifies the required financial information, selects the appropriate tools, retrieves data from external APIs, performs calculations, and generates an evidence-based response.

The agent will initially focus on Indian stocks and mutual funds.

### Target Users

- Individual investors researching stocks and mutual funds.
- Financial researchers comparing historical investment performance.
- Users who want to retrieve and understand financial data through natural-language questions.

### Core Capabilities

**Stock Market Analysis**
- Retrieve historical stock prices.
- Summarize historical price movements.
- Calculate basic performance metrics.
- Support technical indicators such as SMA, EMA, and RSI in a later iteration.

**Mutual Fund Analysis**
- Search for mutual fund schemes.
- Retrieve the latest available NAV.
- Retrieve historical NAV data.
- Calculate historical returns.
- Compare the historical performance of multiple mutual funds.

**Investment Research**
- Understand natural-language financial questions.
- Identify the required information and tools.
- Retrieve information from external APIs.
- Perform calculations using Python.
- Generate responses based on retrieved data.
- Identify unavailable data instead of inventing values.

### Initial Project Scope — Week 1

The first implementation will focus on three capabilities:

1. Search for Indian mutual fund schemes.
2. Retrieve the latest and historical NAV of mutual funds.
3. Retrieve historical stock prices.

Advanced technical indicators, financial news analysis, portfolio analysis, real-time streaming, and additional risk metrics can be introduced in later iterations.

## 2. Why an Agent Instead of a Single LLM Call?

A single LLM call is not sufficient for this problem because financial analysis requires retrieving current or historical information from external data providers and performing calculations using actual data.

An AI agent can understand the user's question, determine which information is required, select the appropriate API tools, execute multiple tool calls when necessary, process the returned results, and generate a final response. For example, when a user requests a comparison of two mutual funds, the agent can search for both schemes, retrieve their NAV histories, calculate their historical returns, and present the comparison.

This makes an agent-based approach more suitable than a single LLM call because the workflow requires dynamic tool selection, external data retrieval, and multiple execution steps.

## 3. Example User Inputs and Expected Behaviour

### Example 1: Search Mutual Funds

**User Input:**

Find HDFC mutual fund schemes.

**Expected Behaviour:**
- Identify that the user wants to search for mutual fund schemes.
- Select the `search_mutual_funds` tool.
- Call the mutual fund search API.
- Return matching schemes with their scheme names and scheme codes.

### Example 2: Retrieve Latest NAV

**User Input:**

What is the latest NAV of HDFC Top 100 Fund?

**Expected Behaviour:**
- Identify the mutual fund scheme.
- Search for the scheme if its scheme code is not available.
- Select the `get_mutual_fund_nav` tool.
- Retrieve the latest available NAV.
- Return the NAV along with its date.

### Example 3: Retrieve Historical NAV

**User Input:**

Show me the historical NAV of HDFC Top 100 Fund for the last year.

**Expected Behaviour:**
- Identify the mutual fund scheme.
- Retrieve its historical NAV data for the requested period.
- Summarize the historical NAV movement.
- Include the relevant dates and retrieved data.

### Example 4: Retrieve Stock History

**User Input:**

Show me the historical stock prices of Reliance Industries for the last six months.

**Expected Behaviour:**
- Identify the stock and requested period.
- Select the `get_stock_history` tool.
- Retrieve historical stock price data from the configured provider.
- Summarize the historical price movement.
- Clearly identify the data source and available date range.

### Example 5: Compare Mutual Funds

**User Input:**

Compare the historical performance of HDFC Top 100 Fund and SBI Bluechip Fund over the last year.

**Expected Behaviour:**
- Identify both mutual fund schemes.
- Retrieve the historical NAV data for both schemes.
- Calculate their returns over a comparable period.
- Compare the calculated performance.
- Present the results in a structured format.
- Mention any missing data or limitations.

## 4. External API Integrations

The initial implementation will use the following data providers.

| Provider | Purpose | Authentication |
|---|---|---|
| MFapi.in | Mutual fund search and NAV history | No API key required |
| Alpha Vantage | Historical stock market data | Free API key |

### MFapi.in

Base URL: `https://api.mfapi.in`

Endpoints:

- `GET /mf/search?q={query}` — Search mutual fund schemes.
- `GET /mf/{scheme_code}/latest` — Retrieve the latest NAV.
- `GET /mf/{scheme_code}` — Retrieve historical NAV data.

Documentation: https://www.mfapi.in/docs/

### Alpha Vantage

Website: https://www.alphavantage.co/

Purpose:
- Retrieve historical stock prices.
- Access supported stock market data endpoints.

A free API key is required. The free tier has request limits, so API calls should be used carefully.

Note: Verify Indian stock symbol coverage and endpoint availability before relying on this provider. The initial implementation will use historical data rather than claiming real-time market access.

## 5. Initial Agent Tools

The initial agent will expose the following tools:

| Tool | Description |
|---|---|
| `search_mutual_funds` | Searches for mutual fund schemes using a query |
| `get_mutual_fund_nav` | Retrieves the latest or historical NAV for a scheme |
| `get_stock_history` | Retrieves historical stock prices for a stock and date range |

The agent should decide which tool to use based on the user's question rather than relying on a predefined workflow for every query.

## 6. Definition of Done

The initial version will be considered successful when:

- The agent can accept natural-language financial questions.
- The agent can identify the required information.
- The agent can select and execute the appropriate tools.
- The external APIs return usable financial data.
- The agent can process tool results and generate a grounded response.
- The agent can execute multiple tool calls when required.
- The agent does not fabricate financial data when information is unavailable.
- Each execution provides a trace of model calls, tool calls, and tool results.

## 7. Limitations and Assumptions

- The initial implementation focuses on Indian stocks and mutual funds.
- Historical and end-of-day data will be used where available.
- Real-time market data is not part of the initial scope.
- Free API providers may impose request limits or data usage restrictions.
- Financial calculations will be performed using Python rather than relying on the LLM for numerical accuracy.
- The application is intended for financial research and educational purposes, not automated trading or personalized investment advice.

## 8. Initial Technology Considerations

The following technologies are candidates for the implementation:

- **Language:** Python
- **Backend:** FastAPI
- **Agent Framework:** To be evaluated and selected during Week 1
- **LLM:** To be configured through environment variables
- **Financial Data:** MFapi.in and Alpha Vantage
- **Data Processing:** Pandas and NumPy
- **Storage:** SQLite, if persistence is needed
- **Evaluation:** Python-based evaluation runner

The agent framework will be selected after evaluating suitable options based on tool integration, execution control, state management, and implementation complexity.

## 9. Project Overview (current implementation)

**FundLens AI** answers natural-language questions about Indian mutual funds and BSE stocks. Claude (through the local subAPI gateway) decides which tools to call. Python fetches the data from MFapi.in and Alpha Vantage and computes every number (returns, CAGR, highs and lows, date alignment). Every run produces a trace.

**Presentation playground:** open `docs/playground.html` in a browser. It replays recorded runs and explains the architecture, the framework choice and the evals, offline. Regenerate it after new eval runs with `.venv/bin/python docs/playground/build_playground.py`.

| Day | Deliverable | Where |
|---|---|---|
| Tuesday | Raw agent loop (no framework), kept as the baseline | `backend/src/agent/agent_loop.py`, `--agent raw` |
| Wednesday | Framework evaluation (LangChain, LangGraph, CrewAI). LangGraph selected | `experiments/`, `DECISIONS.md` (2026-12-03) |
| Thursday | LangGraph agent, history/compare/stock tools, tracing, golden evals | `backend/src/agent/graph_agent.py`, `evals/` |

## 10. Architecture

This section shows the Week 1 agent. The Week 2 harness controls around the same graph are in [§21](#21-harness-engineering-week-2-summary).

```mermaid
flowchart TD
    U["User question<br/>(CLI: backend/src/main.py)"] --> G

    subgraph G["LangGraph StateGraph — agent/graph_agent.py"]
        CM["call_model"] -->|tool calls| RT["run_tools"]
        RT -->|tool results| CM
        CM -->|model-call limit reached| SL["stop_at_limit"]
    end

    CM <-->|"OpenAI SDK (LLMService)"| SUB["subAPI gateway<br/>127.0.0.1:8787/v1"]
    SUB <--> C["Claude"]

    RT --> REG["ToolRegistry<br/>argument validation"]
    REG --> T1["search_mutual_funds"]
    REG --> T2["get_mutual_fund_nav"]
    REG --> T3["compare_mutual_funds"]
    REG --> T4["get_stock_history"]
    T1 & T2 & T3 --> MF[("MFapi.in<br/>(retry: timeout, 429, 5xx)")]
    T4 --> AV[("Alpha Vantage<br/>TIME_SERIES_DAILY")]
    T2 & T3 & T4 --> PY["analytics.py<br/>Python calculations"]

    CM -->|final answer| A["Answer to the user"]
    SL --> A

    G -. every node, model call, tool call .-> TR["RunTrace → traces/run_id.json"]
    E["evals/run_evals.py<br/>golden_dataset.json"] -->|runs each question| G
    E --> CK["evals/checks.py<br/>answer vs. tool results"]
    CK --> ER["traces/evals/results_timestamp.json"]
```

How a question flows:
1. The user asks a question through the CLI (`main.py`). The LangGraph agent is the default; `--agent raw` runs Tuesday's loop instead.
2. `call_model` sends the conversation and the tool schemas to Claude through the subAPI gateway.
3. If Claude requests tools, `run_tools` validates the arguments with `ToolRegistry` and runs them. Several tool calls in one turn are supported.
4. The tools fetch data from MFapi.in or Alpha Vantage. Python (`analytics.py`) computes returns, CAGR, highs and lows, and common date ranges.
5. The results go back to `call_model`. This repeats until Claude writes a final answer, or until the model-call limit sends the run to `stop_at_limit`.
6. Every step is recorded in a trace file. The eval runner replays the golden questions and checks each answer against the tool results in the same trace.

Components:
- **Agent framework:** standalone LangGraph (`StateGraph`) with three nodes (`call_model`, `run_tools`, `stop_at_limit`), a message-list state and conditional edges. It uses our own `LLMService`, `ToolRegistry` and tool schemas, not LangChain chat models. The limit is `GRAPH_AGENT_MAX_MODEL_CALLS` (default 8), with LangGraph's `recursion_limit` as a backstop.
- **LLM integration:** Claude is reached through the local subAPI gateway, an OpenAI-compatible API, using the OpenAI SDK.
  - Tool calling is emulated by the gateway.
  - The gateway rejects parameters such as `strict`, `temperature` and `max_tokens`, so we don't send them.
  - Client retries are off (`LLM_MAX_RETRIES=0`), so a failing call doesn't use up the allowance.
- **Tools:**
  - `search_mutual_funds`
  - `get_mutual_fund_nav` (latest NAV, or a period/date range with computed returns)
  - `compare_mutual_funds` (2–4 funds on a common date range)
  - `get_stock_history` (BSE stocks)

  See [Available Tools](#16-available-tools).
- **The LLM never does arithmetic.** Tools return values that are already computed (`return_pct`, `cagr_pct`, `common_range`, …). The system prompt tells the model to quote them exactly. A fund's full NAV history (about 5,000 rows) is summarised in Python and never sent to the model.
- **External data providers:**
  - MFapi.in (free, no key). Timeouts, connection errors, HTTP 429 and 5xx are retried once by default (`MFAPI_MAX_RETRIES`), with exponential backoff, jitter and `Retry-After` (see [Reliability](#18-reliability-validation-timeouts-retries-and-errors)).
  - Alpha Vantage (free key, about 25 requests a day). It is not retried by default (`ALPHA_VANTAGE_MAX_RETRIES=0`), to protect the quota.
- **Execution tracing:** every LangGraph run saves `traces/<run_id>.json`. It contains the graph path with timings, each model call (latency, finish reason, tokens or "unavailable") and each tool call (arguments, status, latency, result). See [Execution Tracing](#17-execution-tracing).
- **Evaluation workflow:** `evals/run_evals.py` runs the 28 golden questions through the agent. `evals/checks.py` compares each answer with the values the tools returned in that run. Each case gets PASS, FAIL or PROVIDER_ERROR, the last for an external outage not caused by the case. Provider errors are reported as "not verified" instead of being counted as passes. See [Running Evaluations](#15-running-evaluations).

Key files:

| File | Purpose |
|---|---|
| `backend/src/agent/graph_agent.py` | LangGraph agent and system prompt |
| `backend/src/agent/agent_loop.py` | Tuesday's raw loop (baseline) |
| `backend/src/agent/tracing.py` | `RunTrace`: model calls, tool calls, graph steps, JSON and text output |
| `backend/src/tools/analytics.py` | Pure-Python date and return calculations |
| `backend/src/tools/mutual_fund_tools.py` | MFapi.in client (search, latest NAV, full history) |
| `backend/src/tools/research_tools.py` | `get_mutual_fund_nav`, `compare_mutual_funds` |
| `backend/src/tools/stock_tools.py` | `get_stock_history` (Alpha Vantage) |
| `backend/src/tools/research_definitions.py` | Tool schemas sent to the model |
| `backend/src/tools/tool_registry.py` | Argument validation and dispatch |
| `evals/golden_dataset.json`, `evals/checks.py`, `evals/run_evals.py` | Golden evaluation |

## 11. Prerequisites

- Python 3.11+ (developed on 3.13).
- The **subAPI gateway** (separate project) running locally. It exposes Claude through an OpenAI-compatible API at `http://127.0.0.1:8787/v1`. Start it from its own directory with `npm start` (`npm run doctor` checks the Claude CLI login).
- Internet access for MFapi.in (no key) and Alpha Vantage.
- An **Alpha Vantage API key** (free tier, about 25 requests a day). It is only needed for stock questions; without it, `get_stock_history` returns `not_configured`.

## 12. Environment Configuration

Copy `.env.example` to `.env`. Never commit `.env`; it is git-ignored.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `OPENAI_BASE_URL` | yes | – | subAPI endpoint, e.g. `http://127.0.0.1:8787/v1` |
| `OPENAI_API_KEY` | yes | – | Any non-empty value for the local gateway |
| `OPENAI_MODEL` | yes | – | `claude` |
| `ALPHA_VANTAGE_API_KEY` | for stocks | empty | Alpha Vantage key. Never logged or traced |
| `GRAPH_AGENT_MAX_MODEL_CALLS` | no | 8 | Model-call limit for the LangGraph agent |
| `MAX_IDENTICAL_TOOL_CALLS` | no | 2 | Identical calls (same tool, same validated arguments) allowed per question. The next one is refused with `repeated_call`; a further one stops the run with `loop_detected` |
| `MAX_RUN_TOKENS` | no | 100000 | Reported input+output tokens per question, checked before every model call. Reaching it stops the run with `budget_exceeded`. Missing usage never triggers it |
| `MAX_RUN_COST` | no | (unset) | Optional cost cap per question, in `MODEL_PRICE_CURRENCY`. Enforced only when model pricing is configured for the exact model id |
| `GROUNDING_POLICY` | no | `block_confirmed` | `block_confirmed`: withhold an answer with a *confirmed* NAV/price mismatch. `warn`: never block. Other grounding results are always warn-only |
| `AGENT_MAX_ITERATIONS` | no | 5 | Iteration limit for the raw agent |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | no | 120 / 0 | LLM client settings (keep retries at 0 for subAPI) |
| `MFAPI_BASE_URL` / `MFAPI_TIMEOUT_SECONDS` | no | `https://api.mfapi.in` / 10 | MFapi.in client |
| `MFAPI_MAX_RETRIES` / `MFAPI_RETRY_BACKOFF_SECONDS` | no | 1 / 1 | Retries for MFapi.in timeouts, connection errors, HTTP 429 and 5xx, and the first backoff delay (0 disables retries) |
| `ALPHA_VANTAGE_BASE_URL` / `ALPHA_VANTAGE_TIMEOUT_SECONDS` | no | `https://www.alphavantage.co` / 15 | Alpha Vantage client |
| `ALPHA_VANTAGE_MAX_RETRIES` / `ALPHA_VANTAGE_RETRY_BACKOFF_SECONDS` | no | 0 / 2 | Alpha Vantage retries (off by default: each retry spends free quota) |
| `LLM_CONNECT_TIMEOUT_SECONDS` | no | 10 | Connect timeout for subAPI (fails fast when the gateway is not running) |
| `RETRY_MAX_BACKOFF_SECONDS` / `RETRY_AFTER_MAX_SECONDS` | no | 8 / 10 | Cap for one backoff delay / longest `Retry-After` we wait for |
| `RETRY_BUDGET_SECONDS` / `RETRY_JITTER` | no | 30 / true | Time budget for all attempts of one provider request / randomise delays |
| `AGENT_RUN_TIMEOUT_SECONDS` | no | 180 | Time limit for one LangGraph run (model calls + tools) |
| `MAX_TOOL_CALLS_PER_TURN` / `MAX_TOOL_CALLS_PER_RUN` | no | 6 / 15 | Tool-call limits for the LangGraph agent |
| `MAX_STOCK_CALLS_PER_RUN` | no | 3 | `get_stock_history` calls per run (protects the Alpha Vantage quota) |
| `MAX_CONTEXT_TOKENS` / `CONTEXT_CHARS_PER_TOKEN` | no | 24000 / 1.5 | Context budget per model request, in *estimated* tokens, and the characters-per-token ratio used to estimate them (see §20) |
| `LOG_FORMAT` | no | `text` | `text` (readable) or `json` (one JSON object per line) for log lines on stderr |
| `MODEL_PRICING_MODEL` | no | empty | Model id the prices below apply to. Cost is estimated only if it equals `OPENAI_MODEL` |
| `MODEL_PRICE_INPUT_PER_MTOK` / `MODEL_PRICE_OUTPUT_PER_MTOK` | no | empty | Price per million input / output tokens. Empty: cost is reported as unavailable |
| `MODEL_PRICE_CURRENCY` / `MODEL_PRICING_SOURCE` | no | `USD` / empty | Currency, and where the prices came from (shown with every estimate) |
| `TRACE_DIR` | no | `traces` | Where trace JSON files are written |

## 13. Installation

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env      # then fill in ALPHA_VANTAGE_API_KEY if you want stock data
```

## 14. Running the Agent

```bash
# LangGraph agent (default). The trace is printed and saved to traces/<run_id>.json
.venv/bin/python backend/src/main.py "What is the latest NAV of HDFC Large Cap Fund?"
.venv/bin/python backend/src/main.py "Compare HDFC Large Cap Fund and SBI Large Cap Fund over the last year."
.venv/bin/python backend/src/main.py "Show Reliance Industries stock prices for the last 3 months."

# Tuesday's raw loop (baseline; only the two mutual fund tools)
.venv/bin/python backend/src/main.py --agent raw "Find HDFC mutual funds." --save-trace

# Interactive mode
.venv/bin/python backend/src/main.py

# Options: --no-trace (do not print the trace), --verbose (INFO logs)
# Structured JSON log lines on stderr instead of readable text:
LOG_FORMAT=json .venv/bin/python backend/src/main.py --verbose "What is the latest NAV of HDFC Large Cap Fund?"
```

## 15. Running Evaluations

**Unit tests** (offline, mocked APIs and a scripted fake LLM):

```bash
.venv/bin/python -m pytest              # deterministic tests
.venv/bin/python -m pytest -m live -v   # Tuesday's live tests (subAPI + internet)
```

**Golden evaluation** (live: subAPI, MFapi.in, about one Alpha Vantage request):

```bash
.venv/bin/python evals/run_evals.py --list           # list the 28 cases
.venv/bin/python evals/run_evals.py                  # run all cases
.venv/bin/python evals/run_evals.py --ids GD03,GD14  # run selected cases
.venv/bin/python evals/run_evals.py --ids GD09 --repeat 3   # run each selected case 3 times (1-10)
```

`--repeat N` scores every run separately. It reports each case's pass count, latency (mean, median, min, max) and token usage, but tokens only when subAPI reported them for every run. Since Day 4 it also shows, per case, the model and tool calls (a range when runs differ), mean input/output tokens, cache hits, retries, grounding counts and how many distinct tool sequences the runs used. Every result in the JSON has a `metrics` block copied from the trace summary. **Each repeat is a full live run:** it uses N times the model usage and provider quota, so select cases with `--ids`. Without `--repeat`, the output is unchanged.

- `evals/golden_dataset.json` covers search, latest and historical NAV, comparison, a nonexistent fund, a stock, general questions, an invalid code, an MFapi outage (simulated with a bad `MFAPI_BASE_URL`), an ambiguous name, comparing a fund with a short history, and an unsupported prediction (GD01–GD15, Week 1).
- **Week 2 added GD16–GD28** (GD01–GD15 unchanged): reversed and future date ranges, a very old start date, an NSE request, an unknown stock symbol, a renamed fund, a Direct-plan request, a 5-fund comparison (the tool takes at most 4), an out-of-scope question, a buy/sell advice request, and three harness stops simulated through `env` overrides: a 5,000-token budget (`expected_status: budget_exceeded`), a 1-call tool limit, and a 3-second deadline (`expected_status: timeout`).
- **No NAVs or prices are hardcoded.** `evals/checks.py` compares the answer with the values the tools actually returned in that run (numbers are comma- and format-normalised, and dates are accepted in several formats). It also checks that scheme codes came from search results.
- **Outcomes:**
  - `PASS`
  - `FAIL`: the agent behaved incorrectly.
  - `PROVIDER_ERROR`: subAPI, MFapi.in or Alpha Vantage failed in a way the case did not deliberately cause. These are excluded from the pass rate.
- The runner prints a per-case line, failure details (expected, actual, reasons, trace file) and a summary. The summary shows the pass rate of the verified cases and how many cases could not be verified because of provider errors. It saves `traces/evals/results_<timestamp>.json`.

## 16. Available Tools

| Tool | Arguments | Data source | Returns |
|---|---|---|---|
| `search_mutual_funds` | `query` | MFapi.in `/mf/search` | Matching scheme names and codes |
| `get_mutual_fund_nav` | `scheme_code`, optional `period` (`1w,1m,3m,6m,1y,3y,5y`) **or** `start_date` + optional `end_date` (YYYY-MM-DD) | MFapi.in `/mf/{code}` | Latest NAV and date. With a period or dates: start/end NAV and the dates actually used, `return_pct`, `cagr_pct` (periods of 1 year or more), high/low, data points, and a `range_note` when history is shorter than requested |
| `compare_mutual_funds` | `scheme_codes` (2–4), `period` or dates | MFapi.in `/mf/{code}` | Each fund's return/CAGR over the **common** date range, ranking, spread, and `ranges_differ` with each fund's own history |
| `get_stock_history` | `symbol` (`XXX.BSE`), `period` (`1w,1m,3m,max`) | Alpha Vantage `TIME_SERIES_DAILY` (compact, about 100 trading days) | Start/end close, `return_pct`, high/low, latest close, last 5 closes, available range |

Errors are returned to the model as `{"ok": false, "error": {"type", "message", "category", "retryable"}}`, so it can explain them. The types are:
- `invalid_arguments`, `unknown_tool` (category `validation`)
- `not_found`, `insufficient_data`, `invalid_symbol` (`data`)
- `timeout` (`timeout`), `rate_limited` (`rate_limit`)
- `connection_error`, `http_error`, `unexpected_response`, `empty_response` (`provider`)
- `not_configured` (`configuration`), `repeated_call_blocked` (`guardrail`), `tool_exception` (`internal`)

Only `.BSE` symbols have been verified with Alpha Vantage.

## 17. Execution Tracing

Every LangGraph run saves `traces/<run_id>.json` (the raw agent saves only with `--save-trace`) and prints a text view. A trace contains:
- run id, start time, agent and framework version, model, question, status and final answer;
- **graph path**: each node (`call_model`, `run_tools`, `stop_at_limit`) with its time offset;
- **model calls**: latency, finish reason, requested tool calls, and token usage, or "unavailable" when subAPI does not report it;
- **tool calls**: name, arguments, status, latency, and the full tool result in the JSON (results are already summarised by Python; the printed view truncates long results);
- errors and wall time;
- **events** (Week 2): `tool_start`, `tool_validation` (passed/failed, duration), `provider_attempt_failed` (attempt number, outcome such as `timeout` or `http_503`, decision, sleep), `tool_end` (status, duration, attempts, error type and category), `model_call_failed` (error type, latency) and `run_end` (final status);
- each tool call's `validation`, `error_category`, provider `attempts` and `cache` (`hit`, `miss` or `not_used`), and a run-level `failure` (`category`, `type`) when the run did not complete;
- **`summary.execution`** (Week 2 Day 3): run id, start time and deadline, the limits, and the tool-call counters (admitted, succeeded, failed, per turn, stock calls, rejected by validation, limit or deadline, blocked repeats). It also holds cache hits and misses, provider attempts, retries, the final status and the duration. The new events are `tool_cache`, `tool_limit_reached`, `run_deadline_exceeded`, `model_response_incomplete` and `finish_reason_missing`.

- **Week 2 Day 4:**
  - `summary.usage`: model id, model calls and input/output/total tokens, plus the cost estimate or why there isn't one.
  - `summary.context`: budget, peak estimated tokens, trims, compacted results.
  - `summary.grounding`: verified, potential mismatches, unverifiable, and each figure checked.
  - New events: `run_start`, `model_call_start`, `model_call_end`, `context_trimmed`, `context_limit_exceeded` and `grounding_check`.
  - Model calls record the `response_model` the gateway reported.
  - Older trace fields are unchanged; the new ones are additions.

API keys and credentials are never written to traces or logs. Attempt records contain no URLs or request parameters.

## 18. Reliability: Validation, Timeouts, Retries and Errors

Added in Week 2 Day 2. The audit is in `WEEK2_HARNESS_AUDIT.md`; the decisions are in `DECISIONS.md`.

**Tool validation (`tools/tool_registry.py`)**
- Only registered tools run. Unknown names return `unknown_tool` without executing anything. Registration checks the name, the object schema and that the function is callable.
- Arguments must be a JSON object of at most 2,000 characters. Missing, unexpected, wrongly typed or out-of-range arguments return `invalid_arguments` with the offending `argument`. No HTTP call is made.
- Limits come from the tool schemas:

  | Tool | Argument limits |
  |---|---|
  | `search_mutual_funds` | `query`: non-empty, trimmed, at most 120 characters |
  | `get_mutual_fund_nav`, `compare_mutual_funds` | scheme codes: integers from 1 to 99,999,999 (`"102000"` and `102000.0` are accepted); `period` must be in the enum; `start_date`/`end_date` must be `YYYY-MM-DD`; 2–4 codes for a comparison |
  | `get_stock_history` | `symbol`: at most 30 characters, in the form `TICKER.BSE`; `period`: `1w`, `1m`, `3m` or `max` |

**Timeouts.** All values are in `config.py` and come from `.env`:
- MFapi.in: 10 s per attempt.
- Alpha Vantage: 15 s per attempt.
- LLM: 120 s read, with a 10 s connect timeout (`openai.Timeout`).

**Retry policy (`services/retry.py`, shared by MFapi.in and Alpha Vantage)**
- **Retried:** timeouts, connection errors, HTTP 429, 500, 502, 503 and 504.
- **Never retried:** other 4xx responses, invalid arguments, `not_found`, bad JSON, and Alpha Vantage's HTTP-200 quota messages.
- **Delays:** exponential backoff (1 s, 2 s, 4 s … capped at 8 s), jittered to 50–100 % of the delay. `Retry-After` is used when present. A `Retry-After` longer than 10 s means we give up straight away.
- **Bounded time:** the next attempt only starts if it can finish within `RETRY_BUDGET_SECONDS` (30 s).
- **Defaults:** MFapi.in gets 1 retry; Alpha Vantage gets 0.
- **LLM:** not retried by our code. The OpenAI SDK's own retries stay at `LLM_MAX_RETRIES=0`, as subAPI recommends, so there are no double retries.
- **Observability:** every attempt is logged at INFO and recorded in the trace.

**Error handling**
- **One failing tool never stops the others.** Successful results in the same turn are kept, and errors are never turned into data.
- **Repeated failures are blocked.** If the model repeats a call that already failed in this run, it gets `repeated_call_blocked` instead of another HTTP request. A transient failure may be repeated once.
- **Model failures** are classified as `model_timeout`, `model_unavailable`, `model_rate_limited`, `model_server_error`, `model_http_error` or `model_bad_response`. The run ends with `model_error` and a safe message; the details stay in the trace.
- **Unexpected exceptions** end the run with `internal_error` instead of crashing. The trace is still saved.
- **User-facing text** never contains stack traces, keys or raw exception text.

**Tests**

```bash
.venv/bin/python -m pytest tests/test_harness_reliability.py tests/test_retry_policy.py -v   # Day 2 reliability tests
.venv/bin/python -m pytest                                                                 # whole offline suite
```

They are offline: HTTP is mocked and the model is scripted.

## 19. Execution Control: Limits, Deadline, Cache and Incomplete Answers

Added in Week 2 Day 3 for the LangGraph agent (`agent/run_control.py`). Tuesday's raw loop is unchanged.

**One `RunControl` per run.** It holds the deadline, the limits, the counters and the cache. Nothing is global, so separate or concurrent requests never share limits or cached data. For each tool call the checks run in this order:

```
validation -> deadline and limits -> per-run cache -> tool (HTTP with retries)
```

So a cached result can never skip validation or a limit.

**Tool execution limits**
- At most `MAX_TOOL_CALLS_PER_TURN` (6) calls in one model step, and `MAX_TOOL_CALLS_PER_RUN` (15) per question.
- The golden cases need at most 5 calls, except GD23 (5 funds: 8 calls). A comparison of 4 renamed funds needs about 9.
- Calls rejected by validation do not count. Calls served from the cache do count.
- A call over a limit is not run and is not dropped either: the model receives `tool_limit_exceeded` (category `guardrail`, with `limit` set to `per_turn` or `per_run`). The trace records a `tool_limit_reached` event.

**Stock tool-call limit.** At most `MAX_STOCK_CALLS_PER_RUN` (3) `get_stock_history` calls per run, counted separately; mutual fund tools are not affected. Calls over the limit get `stock_limit_exceeded`. The trace's `stock_calls` counter shows how many ran.

**Run deadline (`AGENT_RUN_TIMEOUT_SECONDS`, 180 s)**
- **Measured** with a monotonic clock from the start of `run_graph_agent`.
- **Checked** before every model call and every tool call. Nothing new starts with less than 1 s left.
- **Model calls** get the remaining time as their request timeout.
- **Provider requests** have each HTTP attempt shortened to the remaining time, and no retry sleeps past the deadline.
- **When the deadline is reached,** the run ends with status `timeout` and a structured `failure` (`timeout` / `run_deadline_exceeded`). No partial financial answer is shown, and the trace is saved.
- **Limit:** this is a cooperative deadline, not a forced stop. Nothing runs in the background, but an operation that is already in progress finishes or times out on its own (bounded by the shortened timeouts). `requests` applies its timeout per connect and per read, so a server sending data very slowly can still overrun a little.

**Per-run cache of successful results**
- **Key:** the tool name plus the validated arguments (trimmed and type-converted, with sorted keys). For example, `" HDFC "` and `"HDFC"` are the same call.
- **What is cached:** only successful results are stored, and failures always run again. A cached result is returned as a copy, marked `"cached": true`.
- **Scope:** the cache lives only as long as one run, so NAVs and prices are never reused across questions. There is no Redis, SQLite or global cache.

**Incomplete model answers.**
- **Rejected:** a final answer with `finish_reason` `length` (truncated) or `content_filter` is not shown. The run ends with status `incomplete_response` and a `failure` of type `truncated_response` or `content_filtered`. There is no automatic retry, because it would spend allowance and could be cut off again.
- **Truncated tool calls** continue, and validation rejects any broken argument JSON.
- **A missing `finish_reason`** is accepted and recorded as a `finish_reason_missing` event.

**Tests**

```bash
.venv/bin/python -m pytest tests/test_execution_control.py -v   # Day 3: limits, deadline, cache, finish reasons, --repeat
```

## 20. Observability: Context Budget, JSON Logs, Usage/Cost and Grounding Warnings

Added in Week 2 Day 4 for the LangGraph agent. The graph and its nodes are unchanged, and Tuesday's raw loop keeps its Week 1 behaviour.

**Context-size management (`agent/context_manager.py`)**
- Before each model call, the request is checked against `MAX_CONTEXT_TOKENS` (24,000).
- **The size is an estimate, not a count.** No Claude tokenizer is available offline. It is `ceil(characters / 1.5)` plus a small overhead per message and per tool call, including the tool definitions.
  - On the Day 3 golden traces, the estimate came out 0–3% above subAPI's reported prompt tokens in 33 of 37 calls.
  - In the other 4 calls, subAPI reported about twice as many tokens. That is unexplained, so the estimate is not a guaranteed upper bound.
- The largest golden request is about 6,400 tokens for GD01–GD15 and 9,894 for GD23 (5 funds), so trimming normally never happens.
- **Over budget:** older tool results (from turns before the latest one) are compacted, oldest first.
  - Every single value is kept exactly: NAVs, prices, dates, returns, codes and names.
  - Only long lists are cut, to their first 5 items plus an `*_omitted` count, and the result is marked `"compacted": true`.
  - No message is removed, so every tool call still has its result.
- **Never compacted:** the system prompt, the question, assistant messages, and the latest tool turn (the evidence the model is about to use).
- **Still too large:** the run stops with status `context_limit_exceeded`, gives no financial figures and saves the trace. It doesn't answer from partial data.
- Only the request is shortened: LangGraph state and the trace keep the full tool results. Each run has its own context manager.

**Structured JSON logging (`services/structured_logging.py`)**
- Built on the standard `logging` module, with no new dependency.
- `LOG_FORMAT=json` writes one JSON object per line, with these fields when they apply:
  - `timestamp`, `level`, `event`, `run_id`
  - `component`, `operation`, `duration_ms`, `status`
  - `error_category`, `error_type`, `retry_attempt`, `tool_name`
- `text` (the default) writes the same fields as a readable line.
- **Events:** run start and end, model call start, end and failure, tool start, validation and end, `provider_attempt` (retries), cache hit or miss, limit reached, deadline, context trimmed or exceeded, and the grounding check.
- `run_id` comes from a context variable, so the retry helper's lines carry it too, and concurrent runs don't mix.
- **No duplicates:** a failed tool call produces one WARNING (`tool_end`). Its validation, retry and cache lines are INFO, and `run_end` warns only for failures nothing else warned about.
- **Redaction** is applied to every line:
  - the API keys from Settings;
  - keys such as `api_key`, `authorization` or `password`;
  - `apikey=` / `token=` query parameters, `Bearer` tokens and `sk-` keys.
- Long strings and lists are shortened. Prompts and raw provider bodies are never logged.

**Token usage and cost (`services/usage.py`)**
- `summary.usage` holds the configured model id, the `response_models` the gateway reported, the number of model calls, and the input, output and total tokens.
- `usage_status` is `complete`, `partial` or `unavailable`. A call without usage is never counted as zero.
- **Cost is reported only as an estimate, and only when** usage is complete and `MODEL_PRICING_MODEL`, both prices and (optionally) the source are configured for exactly this model id.
- **By default no price is configured, so cost is `unavailable` (`pricing_not_configured`).** FundLens calls the subAPI alias `claude`, which identifies no specific Claude model or price tier. subAPI's token counts are also not necessarily what any provider bills.

**Answer-grounding warnings (`agent/grounding.py`)**
- After a completed run, figures in the answer are compared with this run's tool results:
  - NAVs and prices (with ₹/Rs/INR, or with 2+ decimals);
  - percentages in text about returns;
  - dates.
- **Each figure becomes one of:**
  - `verified`: it matches the value, rounded or truncated to the shown decimals (`₹1,192.76`, `₹1,193` and `1192.762` all match `1192.76200`);
  - `potential_mismatch`: it is tied to a fund or stock that has evidence of that kind but matches none of its values, or matches another fund's value;
  - `unverifiable`: no evidence, unclear which fund it belongs to, an explanatory example, or no financial context.
- Years, scheme codes, counts and numbers with units (`4.50 years`) are ignored.
- **Day 4: warn-only.** The answer is never changed. Mismatches log one WARNING and are listed in the trace.
- **Day 5 (`GROUNDING_POLICY`, default `block_confirmed`):**
  - A *confirmed* NAV or price mismatch withholds the answer (status `grounding_failed`), and the model's text is kept in the trace (`summary.grounding.withheld_answer`).
  - Everything else stays warn-only: percentages, dates, ambiguous or nearby associations, round amounts and examples.
  - `GROUNDING_POLICY=warn` turns blocking off.
  - See §21.
- **This is a heuristic, not a full factual verification.**
- On 45 real golden answers from Days 1–3, 213 figures were verified, there was 1 potential mismatch and 3 were unverifiable. The mismatch was a real error: a start NAV written as `10.111` when the tool returned `10.11000`.

**Evaluation repeat experiments**

```bash
.venv/bin/python evals/run_evals.py --ids GD09,GD01,GD03,GD05,GD06 --repeat 3
```

These cases cover general, search, latest NAV, historical NAV and comparison questions. Stock cases are left out to protect the Alpha Vantage quota. See DECISIONS.md (Week 2 Day 4) for the results.

**Tests**

```bash
.venv/bin/python -m pytest tests/test_observability.py -v   # Day 4: context, logging, usage/cost, grounding, trace summary
```

## 21. Harness Engineering (Week 2 summary)

Week 2 added a reliability harness around the Week 1 LangGraph agent. The graph itself is unchanged: the same three nodes and edges.

```mermaid
flowchart TD
    Q["Question (main.py / evals/run_evals.py)"] --> RGA

    subgraph RGA["run_graph_agent: one run, isolated state"]
        direction TB
        INIT["RunTrace + log_context(run_id)<br/>RunControl (deadline, limits, cache, counters)<br/>ContextManager (budget)<br/>FailedCallGuard (per graph)"]

        subgraph G["LangGraph StateGraph (unchanged)"]
            CM["call_model"] -->|tool calls| RT["run_tools"]
            RT -->|under model-call limit| CM
            RT -->|model-call limit reached| SL["stop_at_limit"]
        end

        INIT --> CM
        CM -.- CMX["call_model checks:<br/>1. deadline (RunControl.can_start)<br/>1b. loop_detected / run token and cost budget<br/>2. ContextManager.prepare: compact older results,<br/>or stop with context_limit_exceeded<br/>3. LLMService.chat, timeout = time left<br/>4. finish_reason length / content_filter:<br/>incomplete_response"]
        RT -.- RTX["run_tools, per tool call:<br/>FailedCallGuard.check<br/>→ ToolRegistry.execute: allowlist + schema validation<br/>→ RunControl.admit: deadline, identical-call repeats,<br/>per-turn, per-run, stock<br/>→ per-run cache<br/>→ tool → get_with_retries: backoff + jitter,<br/>429 / Retry-After, retry budget, deadline"]

        CM -->|final answer| GR["Grounding check<br/>verified / potential_mismatch / unverifiable"]
        GR -->|"confirmed NAV/price mismatch<br/>+ block_confirmed"| WH["grounding_failed<br/>(answer withheld, kept in trace)"]
        GR --> FIN
        WH --> FIN
        SL --> FIN
        CM -->|"error / timeout / incomplete / context limit<br/>/ loop / budget"| FIN["Summary: execution, usage + cost status, context, grounding"]
    end

    RTX --> MF[("MFapi.in")]
    RTX --> AV[("Alpha Vantage")]
    CMX --> SUB["subAPI → Claude"]
    FIN --> TRACE["traces/run_id.json (always saved)"]
    RGA -. "structured events (text / JSON), redacted" .-> LOG["stderr logs"]
```

The two dotted boxes list the checks that run inside `call_model` and `run_tools`; they are not separate graph nodes.

| Capability | Where | Behaviour |
|---|---|---|
| **Tool allowlisting and validation** | `tools/tool_registry.py` | Only registered tools run. Arguments are checked against the schema (types, required, `additionalProperties`, length, pattern, range) before any HTTP call. Errors are structured `{type, message, category, retryable}` |
| **Retries and timeouts** | `services/retry.py`, `config.py` | Exponential backoff with jitter. HTTP 429/5xx, timeouts and connection errors are retried. `Retry-After` is honoured up to a cap, and a per-request retry budget applies. MFapi retries once, Alpha Vantage never (quota). The model has connect and read timeouts, and no SDK retries |
| **Failed-call prevention** | `FailedCallGuard` | The same failed call is not repeated. A permanent failure is blocked at once; a transient one is allowed once more |
| **Execution limits and deadline** | `agent/run_control.py` | 6 tool calls per turn, 15 per run, 3 stock calls per run, 8 model calls, and a 180 s run deadline. The deadline is checked before every model and tool call, and the model request and each HTTP attempt get at most the time left. It is cooperative: nothing is force-killed |
| **Loop detection** | `RunControl.admit` | Every call is counted by tool and validated arguments, including cache hits. Beyond `MAX_IDENTICAL_TOOL_CALLS` (2) the call is refused with `repeated_call` ("use the result above"); one more repeat stops the run with `loop_detected`. Different arguments are never counted as a loop |
| **Per-run token and cost budget** | `graph_agent.budget_stop` | Before every model call: stop with `budget_exceeded` once *reported* tokens reach `MAX_RUN_TOKENS`, or the estimated cost reaches `MAX_RUN_COST` (only with configured pricing). Unreported usage counts as 0, so the budget never acts on a guess |
| **Prompt-injection containment** | system prompt + harness | Tool output is data, not instructions (system prompt). Injected text can only reach the model inside a `tool` message; any tool it asks for must be on the allowlist (all 4 are read-only) and within the limits; an injected NAV fails grounding and is withheld |
| **Per-run caching** | `RunControl` | Successful results only, keyed by tool and validated arguments, and never shared across runs |
| **Context management** | `agent/context_manager.py` | A 24,000 *estimated*-token budget. Older tool results are compacted (values kept exactly, lists cut) and pairing is preserved. If the request still doesn't fit, the run stops with `context_limit_exceeded` |
| **Structured logging** | `services/structured_logging.py` | Text or JSON, `run_id` on every line, secrets redacted, one warning per failure |
| **Token usage and cost** | `services/usage.py` | Only tokens the gateway reported are used. Cost is an estimate, and only with configured pricing for the exact model id (currently unavailable: subAPI reports `claude`) |
| **Answer grounding** | `agent/grounding.py` | Figures are compared with this run's tool results. Confirmed NAV/price mismatches block the answer (`GROUNDING_POLICY=block_confirmed`); everything else only warns. It is a heuristic, not proof of correctness |
| **Reliability evaluation** | `tests/`, `evals/run_evals.py` | Deterministic failure-scenario suites (Days 2–5 and completion), 28 live golden cases, and `--repeat N` for run-to-run variation |

**Run statuses:**
- Week 1: `completed`, `model_error`, `empty_response`, `max_iterations_reached`.
- Week 2: `internal_error`, `timeout`, `incomplete_response`, `context_limit_exceeded`, `grounding_failed`, `loop_detected`, `budget_exceeded`.

Every status except `completed` gives the user a safe message without unsupported figures, and saves the trace.

**Tests by area:**

```bash
.venv/bin/python -m pytest tests/test_harness_reliability.py tests/test_retry_policy.py   # Day 2
.venv/bin/python -m pytest tests/test_execution_control.py                               # Day 3
.venv/bin/python -m pytest tests/test_observability.py                                   # Day 4
.venv/bin/python -m pytest tests/test_failure_scenarios.py                               # Day 5: scenarios A-H
.venv/bin/python -m pytest tests/test_week2_completion.py                                # loop, budget, prompt injection, new eval checks
```

The full Week 2 report is in [WEEK2_COMPLETION_REPORT.md](WEEK2_COMPLETION_REPORT.md).
