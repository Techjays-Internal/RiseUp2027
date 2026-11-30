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

| Day | Deliverable | Where |
|---|---|---|
| Tuesday | Raw agent loop (no framework), kept as the baseline | `backend/src/agent/agent_loop.py`, `--agent raw` |
| Wednesday | Framework evaluation (LangChain, LangGraph, CrewAI). LangGraph selected | `experiments/`, `DECISIONS.md` (2026-12-03) |
| Thursday | LangGraph agent, history/compare/stock tools, tracing, golden evals | `backend/src/agent/graph_agent.py`, `evals/` |

## 10. Architecture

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
    T1 & T2 & T3 --> MF[("MFapi.in<br/>(1 retry on timeout / 5xx)")]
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
  - MFapi.in (free, no key). Timeouts, connection errors and HTTP 5xx are retried once (`MFAPI_MAX_RETRIES`).
  - Alpha Vantage (free key, about 25 requests a day). It is not retried, to protect the quota.
- **Execution tracing:** every LangGraph run saves `traces/<run_id>.json`. It contains the graph path with timings, each model call (latency, finish reason, tokens or "unavailable") and each tool call (arguments, status, latency, result). See [Execution Tracing](#17-execution-tracing).
- **Evaluation workflow:** `evals/run_evals.py` runs the 15 golden questions through the agent. `evals/checks.py` compares each answer with the values the tools returned in that run. Each case gets PASS, FAIL or PROVIDER_ERROR, the last for an external outage not caused by the case. Provider errors are reported as "not verified" instead of being counted as passes. See [Running Evaluations](#15-running-evaluations).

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
| `AGENT_MAX_ITERATIONS` | no | 5 | Iteration limit for the raw agent |
| `LLM_TIMEOUT_SECONDS` / `LLM_MAX_RETRIES` | no | 120 / 0 | LLM client settings (keep retries at 0 for subAPI) |
| `MFAPI_BASE_URL` / `MFAPI_TIMEOUT_SECONDS` | no | `https://api.mfapi.in` / 10 | MFapi.in client |
| `MFAPI_MAX_RETRIES` / `MFAPI_RETRY_BACKOFF_SECONDS` | no | 1 / 1 | Retries for MFapi.in timeouts, connection errors and HTTP 5xx (0 disables them) |
| `ALPHA_VANTAGE_BASE_URL` / `ALPHA_VANTAGE_TIMEOUT_SECONDS` | no | `https://www.alphavantage.co` / 15 | Alpha Vantage client |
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
```

## 15. Running Evaluations

**Unit tests** (offline, mocked APIs and a scripted fake LLM):

```bash
.venv/bin/python -m pytest              # deterministic tests
.venv/bin/python -m pytest -m live -v   # Tuesday's live tests (subAPI + internet)
```

**Golden evaluation** (live: subAPI, MFapi.in, about one Alpha Vantage request):

```bash
.venv/bin/python evals/run_evals.py --list           # list the 15 cases
.venv/bin/python evals/run_evals.py                  # run all cases
.venv/bin/python evals/run_evals.py --ids GD03,GD14  # run selected cases
```

- `evals/golden_dataset.json` covers search, latest and historical NAV, comparison, a nonexistent fund, a stock, general questions, an invalid code, an MFapi outage (simulated with a bad `MFAPI_BASE_URL`), an ambiguous name, comparing a fund with a short history, and an unsupported prediction.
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

Errors are returned to the model as `{"ok": false, "error": {"type", "message"}}`, so it can explain them. The types are:
- `invalid_arguments`, `not_found`, `insufficient_data`
- `timeout`, `connection_error`, `http_error`
- `invalid_symbol`, `rate_limited`, `not_configured`

Only `.BSE` symbols have been verified with Alpha Vantage.

## 17. Execution Tracing

Every LangGraph run saves `traces/<run_id>.json` (the raw agent saves only with `--save-trace`) and prints a text view. A trace contains:
- run id, start time, agent and framework version, model, question, status and final answer;
- **graph path**: each node (`call_model`, `run_tools`, `stop_at_limit`) with its time offset;
- **model calls**: latency, finish reason, requested tool calls, and token usage, or "unavailable" when subAPI does not report it;
- **tool calls**: name, arguments, status, latency, and the full tool result in the JSON (results are already summarised by Python; the printed view truncates long results);
- errors and wall time.

API keys and credentials are never written to traces or logs.
