# Week 2, Day 1: FundLens AI Harness Architecture Audit

**Date:** 2026-12-16
**Scope:** read-only audit of the Week 1 implementation at commit `8d29ec3` (`main`). No application code, tests or golden expectations were changed.
**Method:**
- Read every file under `backend/src/`, `evals/` and `tests/`, plus `README.md` and `DECISIONS.md`.
- Ran the offline unit tests and the live golden evaluation.
- Ran eight offline probes against the real graph agent with a scripted LLM and mocked HTTP (section 4.1). The probe script lives outside the repository and nothing was committed.

A capability is marked **Implemented** only where the code was read and, where possible, exercised.

---

## 1. Current Architecture Overview

| Layer | Implementation | File |
|---|---|---|
| Entry point | CLI (single question or interactive REPL). No HTTP API yet: FastAPI is in `requirements.txt` but unused | `backend/src/main.py` |
| Agent framework | **Standalone LangGraph `StateGraph`** (`langgraph==1.2.25`), selected on 2026-12-03. No LangChain chat models, agents or tools are used | `backend/src/agent/graph_agent.py` |
| Baseline agent | Tuesday's hand-written loop, kept and reachable with `--agent raw` | `backend/src/agent/agent_loop.py` |
| LLM integration | OpenAI Python SDK (`chat.completions.create`) pointed at the local **subAPI** gateway (`OPENAI_BASE_URL`, model `claude`). It converts SDK objects into plain dataclasses | `backend/src/services/llm_service.py` |
| Tool layer | `ToolRegistry`: an allowlist, argument validation against a JSON-schema subset, dispatch, and exception wrapping | `backend/src/tools/tool_registry.py` |
| Tool schemas | OpenAI function definitions, with no `strict` flag (subAPI rejects it) | `tools/definitions.py`, `tools/research_definitions.py` |
| Tools | `search_mutual_funds`, `get_mutual_fund_nav` (v2, history-aware), `compare_mutual_funds`, `get_stock_history` | `tools/mutual_fund_tools.py`, `tools/research_tools.py`, `tools/stock_tools.py` |
| Calculations | Pure Python: returns, CAGR, high/low, nearest trading day, common range. The LLM never does arithmetic | `tools/analytics.py` |
| Data providers | MFapi.in (no key; 10 s timeout; 1 retry on timeout, connection error or 5xx). Alpha Vantage `TIME_SERIES_DAILY` compact (key; 15 s timeout; no retry, to protect its quota of about 25 requests a day) | as above |
| Configuration | Frozen `Settings` dataclass loaded from `.env` and the environment. Keys use `repr=False` | `backend/src/config.py` |
| Tracing | `RunTrace` dataclass: model calls, tool calls, graph steps, errors, wall time, tokens. Saved as JSON to `traces/<run_id>.json`, and Python `logging` lines go to stderr | `backend/src/agent/tracing.py` |
| Evaluation | 15 live golden cases with trace-grounded checks and PASS / FAIL / PROVIDER_ERROR outcomes; 110 offline pytest tests; 5 live pytest cases for the raw loop | `evals/`, `tests/` |

## 2. Existing Agent Execution Flow

```
main.py ask()
  └─ run_graph_agent(question)                            graph_agent.py:139
       ├─ load_settings(); LLMService(settings); build_research_registry(settings)
       ├─ RunTrace(...)                                    one per question
       ├─ state = {messages:[system(today), user], model_calls:0, status:"running", final_answer:""}
       └─ app.stream(state, recursion_limit = 2*max+3, stream_mode=["updates","values"])
            │
            ├─ call_model                                  graph_agent.py:63
            │    llm.chat(messages, tool_definitions)  →  subAPI  →  Claude
            │    LLMServiceError → status=model_error, final_answer="Sorry … {exc}"   (END)
            │    records ModelCallRecord (latency, finish_reason, usage | "unavailable")
            │    no tool_calls & content → status=completed                          (END)
            │    no tool_calls & empty   → status=empty_response                     (END)
            │    tool_calls              → route to run_tools
            │
            ├─ run_tools                                   graph_agent.py:90
            │    for EVERY tool_call in the last assistant message (sequential, unbounded):
            │      registry.execute(name, raw_json_args)
            │        unknown name → {"ok":false,"error":{"type":"unknown_tool"}}
            │        bad JSON / schema → invalid_arguments
            │        func(**args); any exception → tool_exception
            │      ToolCallRecord → trace; tool message appended (full JSON result)
            │    model_calls >= GRAPH_AGENT_MAX_MODEL_CALLS (8) → stop_at_limit (END)
            │    else → call_model
            │
            └─ stop_at_limit → status=max_iterations_reached
       ├─ GraphRecursionError caught as a backstop (no other exception is caught)
       ├─ trace.finish(); trace.save(TRACE_DIR)            only reached if nothing raised
       └─ AgentResult(final_answer, status, trace, messages)
```

**How the components interact**

- **State and conversation:** `AgentState` is a `TypedDict` whose `messages` list uses an `operator.add` reducer, so each node appends to it. State lasts for one question only: there is no checkpointer, and the interactive REPL starts every question from scratch. The whole message history, including every tool result, is resent on each model call.
- **Tool selection:** the model chooses tools freely (`tool_choice="auto"`). The graph never fixes the order of tool calls. The system prompt enforces the data rules (codes only from search, quote computed values, refuse predictions).
- **Final response:** the first assistant message with no tool calls and non-empty content becomes `final_answer`. Nothing checks it after generation.
- **Tracing:** `RunTrace` is passed into the node closures. Every model call, tool call, error and graph node is recorded, and `record_*` also writes a log line.
- **Evaluation:** `evals/run_evals.py` calls `run_graph_agent` once per case, applying any case-level environment overrides (for example a dead `MFAPI_BASE_URL`). `evals/checks.py` then grades the answer against the values in the same run's trace.

## 3. Harness Capability Audit

Status legend: **Implemented** = implemented and working (verified); **Partial** = partially implemented; **Missing** = not implemented; **N/A** = not applicable.

| # | Capability | Status | Evidence (verified in code or by probe) | What is missing |
|---|---|---|---|---|
| 1 | Tool argument validation | **Implemented** (with gaps) | `_validate_arguments` (`tool_registry.py:52`): required fields, `additionalProperties:false`, string / integer / array / enum types, non-empty trimmed strings, positive integers, digit-string coercion, `minItems`/`maxItems`. Dates are validated in `ResearchTools._resolve_range` and the BSE symbol by regex in `StockTools`. 20 registry tests | No string length limit (probe P7: a 5,000-character query reached MFapi). No `format`/`pattern` checks in the schema layer. No upper bound on `scheme_code` |
| 2 | Tool allowlisting / unknown-tool rejection | **Implemented** | `ToolRegistry.execute` returns `unknown_tool` without executing anything (`tool_registry.py:134`). Tested in `test_unknown_tool_is_rejected_without_execution` and `test_invalid_and_unknown_tool_calls_are_fed_back` | Not a gap: unknown calls still use up a model step, which is acceptable |
| 3 | Maximum agent execution steps | **Partial** | Model-call limit `GRAPH_AGENT_MAX_MODEL_CALLS=8` routes to `stop_at_limit`, with `recursion_limit = 2*max+3` as a backstop. Tested | **No limit on tool calls per turn or per run** (probe P2: 30 calls in one turn ran 30 HTTP requests). No run-level wall-clock deadline |
| 4 | Model request timeout | **Implemented** | `openai.OpenAI(timeout=LLM_TIMEOUT_SECONDS=120)`; `APITimeoutError` becomes `LLMServiceError` | No overall run budget: 8 × 120 s = 16 minutes of model time is possible |
| 5 | Financial API request timeout | **Implemented** | MFapi `requests.get(timeout=10)`, Alpha Vantage `timeout=15` | The `requests` timeout applies separately to connect and to each read, not to the whole request, so a slow-drip response can exceed it. Calls are sequential, so `compare_mutual_funds` with 4 funds can take up to 4 × (10+1+10) s = 84 s |
| 6 | Retry handling and exponential backoff | **Partial** | MFapi `_get_json`: `MFAPI_MAX_RETRIES=1` with a fixed 1 s sleep, only on timeout, connection error or 5xx. 8 tests. Alpha Vantage is deliberately not retried. The LLM is deliberately not retried (`max_retries=0`, subAPI guidance) | **Not exponential, no jitter**, a single retry only. No retry budget per run. LangGraph `RetryPolicy` is unused (with reason, see DECISIONS) |
| 7 | HTTP errors and rate limits | **Partial** | MFapi 4xx/5xx become `http_error` with the status code. Alpha Vantage's HTTP-200 `Note`/`Information` bodies become `rate_limited`, and the key is scrubbed | **MFapi HTTP 429 is treated as a generic `http_error`, not retried, and `Retry-After` is ignored** (probe P8). subAPI 429 / usage-limit is not told apart from other gateway errors. The eval classifier does not treat 429 as a provider error (probe P8b) |
| 8 | Empty or malformed API responses | **Implemented** | MFapi: non-JSON → `unexpected_response`; wrong shape → `unexpected_response`; empty `data` (HTTP 200) → `not_found`; malformed search items skipped; invalid NAV rows skipped by `build_series`. Alpha Vantage: non-JSON, non-dict, missing series, `Error Message` → `invalid_symbol`, fewer than 2 points → `insufficient_data`. Tested | Search `schemeCode` type is not checked (a string code would pass through) |
| 9 | Model endpoint failure handling | **Partial** | `LLMService.chat` maps timeout, connection, status and API errors to `LLMServiceError`, and no choices to `LLMServiceError`. The graph turns this into `status=model_error`. Tested | **Any other exception crashes the run** (probe P3: `ValueError` propagated and **no trace file was written**). A malformed completion such as `message=None` raises `AttributeError` (probe P4). **`finish_reason="length"` (a truncated answer) is accepted as `completed`** (probe P5). The failed call itself is not recorded as a model call (its latency is lost) |
| 10 | State and context management | **Partial** | Typed `AgentState` with a reducer; `model_calls` counter; one conversation per question; large NAV histories summarised in Python; search capped at 20 results | No token or context budget, and no trimming of old tool results. No multi-turn memory (by design for Week 1). Tool-call ID integrity is not checked (probe P6: duplicate IDs accepted) |
| 11 | Duplicate or repeated tool-call prevention | **Missing** | No result cache or dedupe in the code (searched for cache, seen, dedupe and duplicate). Probe P1: the same `search_mutual_funds("HDFC")` ran 8 times, making 8 HTTP calls, until the step limit | No detection of identical (name, args) calls within a run, no memoisation, no loop detection |
| 12 | Execution tracing and structured logging | **Partial** | Per-run JSON trace: run_id, agent, framework, model, question, graph path with time offsets, every model call and tool call, errors, wall time, final status. Saved for every graph run. Tested | Logs are free-text `key=value` lines, not JSON. `mutual_fund_tools` retry logs have no `run_id`. **Retry attempts are not in the trace.** **No trace is saved if the run raises** (P3). `record_error` writes a duplicate WARNING to stderr |
| 13 | Latency measurement | **Implemented** | Model latency per call, tool latency per call, graph step offsets, wall time, totals in `summary`; the eval records seconds per case | Failed model calls are not timed. Per-attempt retry latency is not broken out. No percentiles across runs |
| 14 | Token usage and cost tracking | **Partial** | Prompt, completion and total tokens per call when subAPI reports them; otherwise `"unavailable"` (never estimated); summed in the trace summary | **No cost tracking** of any kind. No per-run token budget. The eval summary does not aggregate tokens |
| 15 | Error reporting and graceful failure | **Partial** | Structured `{"ok":false,"error":{type,message}}` contract for every tool. Registry wraps tool exceptions as `tool_exception`. Distinct stop statuses. CLI exit code is 1 when not completed. Alpha Vantage key never leaks (tested) | Unhandled exceptions escape `run_graph_agent` (P3, P4). The `model_error` answer shows raw exception text to the user. No error taxonomy or `retryable` flag on errors |
| 16 | Evaluation coverage for failure scenarios | **Partial** | Golden: not found (GD07), invalid code (GD11), MFapi outage (GD12), ambiguity (GD13), short history (GD14), refusal (GD15). Unit: timeout, retry, 4xx, unknown tool, invalid args, step limit, model error, key scrubbing | No deterministic graph-level tests for: tool fan-out, repeated calls, truncated output, malformed completion, unexpected exceptions, Alpha Vantage rate limit end-to-end, MFapi 429, slow-drip timeout, run deadline. Golden evals are live-only, run once (no pass@k) |

**Summary:** 6 implemented (1, 2, 4, 5, 8, 13), 9 partial (3, 6, 7, 9, 10, 12, 14, 15, 16), 1 missing (11), 0 not applicable.

## 4. Reliability Gaps and Their Priorities

### 4.1 Probe evidence

Offline probes ran the real `run_graph_agent` and `ToolRegistry` with the repository's own `FakeLLM` and `fake_http_response` helpers. No network or LLM was used.

| Probe | Scenario | Observed |
|---|---|---|
| P1 | The model repeats `search_mutual_funds("HDFC")` every turn | 8 model calls, 8 identical tool calls, 8 HTTP requests → `max_iterations_reached` |
| P2 | The model requests 30 tool calls in one turn | All 30 executed (30 HTTP requests), status `completed` |
| P3 | The model layer raises `ValueError` (not `LLMServiceError`) | Exception **propagated** out of `run_graph_agent`; **0 trace files written** |
| P4 | Completion with `message=None` | `LLMService.chat` raises `AttributeError`, not `LLMServiceError` |
| P5 | Final answer with `finish_reason="length"` | Accepted as `status=completed` |
| P6 | Two tool calls with the same `tool_call_id` | Both executed and both tool messages sent with the same ID |
| P7 | 5,000-character `query` | Validation passed; the request was sent to MFapi |
| P8 | MFapi returns HTTP 429 with `Retry-After: 5` | 1 attempt, `http_error` "HTTP 429"; the eval classifier counts it as an agent FAIL, not a provider error |

### 4.2 Prioritised gaps

| ID | Priority | Gap |
|---|---|---|
| G1 | **Critical** | Unhandled exceptions crash the run and lose the trace |
| G2 | **Critical** | Unbounded tool fan-out and no run-level budget (time, tool calls) |
| G3 | **High** | No duplicate or repeated tool-call prevention |
| G4 | **High** | Truncated or malformed model output accepted as a final answer |
| G5 | **High** | No runtime grounding guardrail on financial figures in the answer |
| G6 | **Medium** | Retry policy is fixed-delay, single-shot and blind to 429 / `Retry-After` |
| G7 | **Medium** | Observability gaps: retries, failed calls, structured logs, cost |
| G8 | **Medium** | Tool-call protocol integrity and argument size limits |
| G9 | **Medium** | No context or token budget for the conversation state |
| G10 | **Medium** | No deterministic reliability test suite for harness failure modes |
| G11 | **Low** | User-facing error text exposes raw exception detail; duplicate stderr warnings |

**G1: Unhandled exceptions crash the run and lose the trace (Critical)**
- *Missing:* `run_graph_agent` catches only `GraphRecursionError` (`graph_agent.py:176`). `call_model` catches only `LLMServiceError` (`graph_agent.py:67`). `LLMService.chat` assumes `choice.message` and `tc.function.name` exist (`llm_service.py:71-81`). `trace.save` runs only on the success path (`graph_agent.py:182`).
- *At runtime:* an unusual gateway payload (subAPI emulates tool calling), an SDK change or a bug raises out of the agent. The CLI prints a stack trace, and the eval runner aborts the whole run, not just one case. The trace for exactly the failing run is never written.
- *Why it matters:* the failures you most need to debug leave no evidence, and one bad response stops a 15-case eval run.
- *Recommendation:* wrap the stream loop in `try/except Exception` → `status="internal_error"` with a safe message, and save the trace in a `finally` block. Make `LLMService.chat` defensive (missing message, function or ID → `LLMServiceError("malformed response")`).

**G2: Unbounded tool fan-out and no run-level budget (Critical)**
- *Missing:* `run_tools` executes every requested call (`graph_agent.py:93`), with no per-turn or per-run cap and no deadline. Calls are sequential.
- *At runtime:* one model turn can issue dozens of HTTP calls (P2). A few `get_stock_history` calls can use up the **Alpha Vantage free quota of about 25 requests a day** in a single question. The worst-case wall time is about 16 minutes (8 × 120 s of model time, plus tool time).
- *Why it matters:* cost and quota exhaustion, provider bans, and a CLI or eval that appears to hang. A research agent must have predictable bounds.
- *Recommendation:* `MAX_TOOL_CALLS_PER_TURN` (for example 6) and `MAX_TOOL_CALLS_PER_RUN` (for example 16), with calls over the limit returned to the model as a structured error `tool_budget_exceeded`. A per-tool quota for `get_stock_history` (for example 2 per run). `AGENT_RUN_TIMEOUT_SECONDS` (for example 180) checked before each node, ending with `status="timeout"`.

**G3: No duplicate or repeated tool-call prevention (High)**
- *Missing:* no cache or dedupe anywhere (P1).
- *At runtime:* the model loops on the same search or NAV call until the step limit. MFapi gets hammered, and Alpha Vantage quota is used twice for the same symbol.
- *Why it matters:* this is the most common agent failure mode. It wastes steps that a rename recovery (which needs 4 calls) depends on.
- *Recommendation:* a per-run memo keyed by `(tool_name, canonical_json(validated_args))`. A repeat of a successful call returns the cached result marked `"cached": true`. After N identical calls, return a `duplicate_call` error telling the model to answer with the data it already has. Record cache hits in the trace.

**G4: Truncated or malformed model output accepted as a final answer (High)**
- *Missing:* `finish_reason` is recorded but never acted on (P5). Duplicate or empty tool-call IDs are not checked (P6).
- *At runtime:* an answer cut off mid-number ("NAV was 1,2") is shown as complete. Duplicate IDs make the tool-message pairing ambiguous, and the gateway may reject the next turn.
- *Why it matters:* a truncated financial figure is wrong data presented as fact.
- *Recommendation:* treat `finish_reason == "length"` as `status="truncated_response"`, or allow one continuation, flagged in the trace. Normalise tool-call IDs (synthesise unique IDs when they are missing or duplicated).

**G5: No runtime grounding guardrail on financial figures (High)**
- *Missing:* `evals/checks.py` checks numbers against tool results offline, but nothing does this at run time. The final answer goes out unchecked (`graph_agent.py:82-84`).
- *At runtime:* the model can paraphrase, round wrongly or invent a figure (for example a NAV from its training data). The prompt forbids this, but nothing enforces it.
- *Why it matters:* this is the core trust property of a financial research agent. It was already proposed in the Week 1 reflection, item 2.
- *Recommendation:* a deterministic post-answer node `verify_grounding`. It extracts numbers and dates from the answer and matches them against values in this run's tool results, reusing `number_variants` and `date_variants`. Unsupported figures are flagged in the trace (`grounding: {supported, unsupported}`); start in warn-only mode and decide later whether to block or regenerate.

**G6: Retry policy is fixed-delay, single-shot and blind to 429 (Medium)**
- *Missing:* `mutual_fund_tools.py:49-57` uses a fixed `time.sleep(backoff)` with no exponential growth and no jitter. 429 is not treated as retryable, and `Retry-After` is ignored (P8). There is no shared retry policy for Alpha Vantage or the LLM (both are deliberately not retried).
- *At runtime:* Friday's GD05 hit two MFapi hangs in a row and was lost. A rate-limited MFapi gets a "failed" answer instead of a short wait.
- *Why it matters:* the providers are free and flaky, and reliability is the main Week 2 theme.
- *Recommendation:* one small `RetryPolicy` helper (attempts, base, factor, max delay, jitter, retryable predicate, `Retry-After` honoured up to a cap), used by MFapi. Keep the LLM and Alpha Vantage at 0 retries, but classify 429 as `rate_limited` for both. Add 429 to the eval provider-error classifier (this changes classification, not any case expectation).

**G7: Observability gaps (Medium)**
- *Missing:* retry attempts are invisible in the trace (DECISIONS §4). Failed model calls produce no `ModelCallRecord`. Logs are free text and the tool layer has no `run_id`. No cost figure. `record_error` duplicates every tool error to stderr as a WARNING.
- *Why it matters:* it is hard to tell "slow provider" from "slow model" from "agent looping" across many runs, and the eval output is cluttered.
- *Recommendation:* `ToolCallRecord.attempts` (per-attempt status and latency). Record failed model calls with `status="error"`. An optional JSON log formatter with `run_id` taken from a `contextvars` variable. `cost_usd` per run from a configurable per-token price table (`"unavailable"` when tokens are missing). Aggregate tokens, latency and cost in the eval summary.

**G8: Tool-call protocol integrity and argument limits (Medium)**
- *Missing:* no `maxLength` support (P7). Duplicate IDs (P6). The search `schemeCode` type is not checked.
- *Recommendation:* support `maxLength` and `pattern` in `_validate_arguments` and add them to the schemas (query ≤ 100 characters, dates `^\d{4}-\d{2}-\d{2}$`, symbol pattern). Coerce or validate `schemeCode` to `int` in search results.

**G9: No context or token budget (Medium)**
- *Missing:* every tool result is resent on every model call (`graph_agent.py:66`). There is no size cap on a single tool message and no running token budget.
- *At runtime:* with 8 calls, each holding up to 20 search results plus comparison payloads, prompts grow on every step (noted on Tuesday). Latency and allowance usage rise, and prompts could hit gateway limits.
- *Recommendation:* cap the serialized tool-result size (truncate with a `truncated` flag), set a `MAX_PROMPT_TOKENS` budget from reported usage, and optionally compact older search results once a code has been chosen. Multi-turn memory (a LangGraph checkpointer) is a separate, later decision.

**G10: No deterministic reliability test suite for harness failure modes (Medium)**
- *Missing:* P1–P8 have no tests. Golden evals need live services and run once.
- *Recommendation:* add `tests/test_harness_reliability.py` (section 8) using the existing `FakeLLM` and `fake_http_response`. Add `--repeat N` to `run_evals.py` for pass@k without touching any case.

**G11: Error text and log noise (Low)**
- *Missing:* `final_answer = f"Sorry, the language model could not be reached: {exc}"` (`graph_agent.py:70`) shows gateway URLs and HTTP messages to the user. The duplicate stderr warnings were already noted in DECISIONS.
- *Recommendation:* a generic user message, with the detail kept in the trace. Log tool errors at INFO, since they are already in the trace.

## 5. Recommended Improvements (by area)

**Tool validation and guardrails**
- `maxLength` and `pattern` support in the registry, with schema limits (G8).
- Tool-call ID normalisation (G4).
- A per-tool quota for `get_stock_history` (G2).
- A runtime grounding check on final answers, warn-only first (G5).

**Timeouts, retries and error handling**
- A run-level deadline `AGENT_RUN_TIMEOUT_SECONDS` (G2).
- A catch-all in `run_graph_agent` with trace saving in `finally`, and a defensive `LLMService` (G1).
- Exponential backoff with jitter and `Retry-After` for MFapi. 429 classified as `rate_limited` everywhere (G6).
- `finish_reason="length"` handling (G4).
- Sanitised user-facing errors (G11).

**Agent state and context management**
- A tool-result size cap and a prompt-token budget (G9).
- A per-run tool-result memo stored with the run (G3).
- Keep one conversation per question for now. Record any decision about multi-turn memory in DECISIONS.md.

**Execution limits and loop prevention**
- Per-turn and per-run tool-call caps (G2).
- Duplicate-call detection with a structured `duplicate_call` error (G3).
- Keep `GRAPH_AGENT_MAX_MODEL_CALLS=8` and the recursion backstop.

**Observability and tracing**
- Retry attempts in `ToolCallRecord`; failed model calls recorded (G7).
- New trace fields: `limits` (configured budgets), `budget_usage`, `cache_hits`, `grounding`, `cost_usd`.
- Optional JSON logging with `run_id`; remove duplicate stderr warnings (G7, G11).

**Reliability testing and evaluation**
- An offline harness reliability suite (section 8) (G10).
- `--repeat N` / pass@k and token, latency and cost aggregates in `run_evals.py`.
- New golden cases are added only as new IDs (GD16+). Existing GD01–GD15 expectations stay unchanged.

## 6. Proposed Implementation Plan (Week 2, Days 2–5)

Each day ends with `pytest` green, the golden eval rerun and the result recorded in DECISIONS.md.

| Day | Focus | Work items | Gaps closed |
|---|---|---|---|
| **Day 2** | Graceful failure and hard limits | Catch-all and trace save in `finally`; defensive `LLMService`; `finish_reason=length`; tool-call ID normalisation; per-turn and per-run tool-call caps; run deadline; reliability tests for each | G1, G2, G4 |
| **Day 3** | Loop prevention and retries | Per-run tool memo and `duplicate_call`; `RetryPolicy` helper (exponential, jitter, `Retry-After`, cap) for MFapi; 429 → `rate_limited`; eval classifier treats 429 as a provider error; `maxLength`/`pattern` validation | G3, G6, G8 |
| **Day 4** | Observability and context | Retry attempts and failed model calls in the trace; budget and cache fields; cost estimate; JSON log option with `run_id`; tool-result size cap and prompt-token budget; quieter stderr | G7, G9, G11 |
| **Day 5** | Guardrails and evaluation | Grounding verifier node (warn-only); `--repeat N` and pass@k; new golden failure cases GD16+ (Alpha Vantage rate limit, NSE symbol, date edge cases); final before/after comparison and Week 2 reflection | G5, G10 |

Principles:
- No new dependencies; everything fits in the standard library, `requests`, `openai` and `langgraph`.
- New limits are configurable through `Settings`, with defaults that keep the current golden behaviour.
- New behaviour is added in the LangGraph agent. Shared fixes in `LLMService` or `MutualFundTools` also benefit the raw loop, which must keep passing its tests.

## 7. Existing Functionality That Must Not Be Broken

- **CLI contract:** `main.py "question"`, interactive mode, `--agent raw|graph`, `--save-trace`, `--no-trace`, `--verbose`, and exit code 1 when the status is not `completed`.
- **Raw loop baseline:** `agent/agent_loop.py`, `tools/definitions.py`, `build_default_registry` and the 15 `test_agent_loop.py` tests. The `experiments/` folder (Wednesday spikes) stays untouched.
- **LangGraph agent:** node names (`call_model`, `run_tools`, `stop_at_limit`); the status values `completed`, `model_error`, `empty_response` and `max_iterations_reached` (new statuses may be added, not renamed); multiple tool calls per turn; the `run_graph_agent(...)` signature and `AgentResult` fields.
- **Tool contract:** `{"ok": true, "data"}` / `{"ok": false, "error": {"type", "message"}}`; the existing error types; tool names and argument schemas; the search cap of 20; MFapi empty `data` → `not_found`.
- **Calculations in Python only:** `analytics.py` semantics (nearest trading day on or before a date, CAGR only for periods of 1 year or more, common range for comparisons).
- **subAPI constraints:** no `strict`, `temperature`, `stop` or `max_tokens`; `LLM_MAX_RETRIES=0`; no automatic LLM retries.
- **Alpha Vantage:** `.BSE` only, `compact` only, no automatic retries; the key is never logged or traced (`test_network_errors_never_include_key`, `test_rate_limit_message_is_scrubbed`, `test_settings_repr_hides_keys`).
- **MFapi retry behaviour already tested:** retry on timeout, connection error and 5xx; no retry on 4xx or `not_found`; `MFAPI_MAX_RETRIES=0` disables retries.
- **Trace format:** existing JSON fields (`run_id`, `steps`, `model_calls`, `tool_calls`, `summary`, `wall_ms`, …) stay. New fields are additive.
- **Evaluation:** `golden_dataset.json` GD01–GD15 and their checks stay unchanged; the PASS / FAIL / PROVIDER_ERROR semantics and the "verified" summary remain.

## 8. Suggested Reliability Tests

All offline and deterministic (`FakeLLM` plus mocked `requests.get`), in a new `tests/test_harness_reliability.py`. Each test starts as a failing test for its gap, then passes once the gap is closed.

| Test | Asserts | Gap |
|---|---|---|
| `test_unexpected_model_exception_is_contained` | `ValueError` from the LLM → `status="internal_error"`, safe answer, **trace file written** | G1 |
| `test_malformed_completion_is_model_error` | `message=None` / missing function → `LLMServiceError` → `model_error` | G1 |
| `test_tool_calls_per_turn_capped` | 30 calls in one turn → at most N executed, the rest get `tool_budget_exceeded`, HTTP count ≤ N | G2 |
| `test_tool_calls_per_run_capped` | a run cannot exceed `MAX_TOOL_CALLS_PER_RUN` | G2 |
| `test_stock_tool_quota_per_run` | a 3rd `get_stock_history` in one run is refused without an HTTP call | G2 |
| `test_run_deadline_stops_agent` | a fake clock beyond the deadline → `status="timeout"`, trace saved | G2 |
| `test_identical_tool_call_served_from_cache` | the same (name, args) twice → 1 HTTP call, second result `cached: true` | G3 |
| `test_repeated_identical_calls_get_duplicate_error` | repeated N+1 times → `duplicate_call` error, run ends before the step limit | G3 |
| `test_truncated_answer_not_completed` | `finish_reason="length"` → not `completed` | G4 |
| `test_duplicate_tool_call_ids_normalised` | unique IDs in tool messages | G4 |
| `test_grounding_flags_unsupported_number` | an answer with a NAV not in the tool results → `grounding.unsupported` is non-empty | G5 |
| `test_grounding_accepts_tool_values` | an answer quoting the tool NAV and date → no unsupported values | G5 |
| `test_mfapi_429_retried_after_retry_after` | 429 + `Retry-After: 1` then 200 → success, sleep ≈ 1 s (patched) | G6 |
| `test_backoff_is_exponential_with_cap` | delays grow by the factor and are capped | G6 |
| `test_alpha_vantage_429_is_rate_limited` | HTTP 429 → `rate_limited`, no retry | G6 |
| `test_eval_classifies_429_as_provider_error` | `provider_error()` returns a reason for a 429 | G6 |
| `test_retry_attempts_recorded_in_trace` | `ToolCallRecord.attempts` lists each attempt with its latency | G7 |
| `test_failed_model_call_recorded` | a failed call appears in `model_calls` with `status="error"` and its latency | G7 |
| `test_query_max_length_enforced` | a 5,000-character query → `invalid_arguments`, no HTTP call | G8 |
| `test_tool_result_size_capped` | an oversized result is truncated and flagged | G9 |
| `test_user_error_message_has_no_exception_detail` | the `model_error` answer does not contain the URL or exception text | G11 |
| `test_existing_statuses_unchanged` | regression: the current stop statuses and node path for the happy path | §7 |

Live, added later as new golden IDs (never editing GD01–GD15): an Alpha Vantage rate-limit simulation (bad key or a mocked base URL), an NSE or unknown stock symbol, a future or reversed date range, a very old start date, and a multi-turn clarification (if memory is added).

## 9. Baseline (Day 1)

Run on 2026-12-16 against live subAPI (Claude), MFapi.in and Alpha Vantage. Before the run, the subAPI `/v1/models` endpoint returned HTTP 200 and an MFapi.in search returned HTTP 200 in 0.14 s. No test, check or expectation was modified.

**Offline unit tests:** `.venv/bin/python -m pytest -q`
- 110 passed, 0 failed, 5 deselected (the `live` marker), in 0.62 s.

**Golden evaluation:** `.venv/bin/python evals/run_evals.py`. Results are in `traces/evals/results_20261216_133904.json` (git-ignored).

| Metric | Value |
|---|---|
| Total cases | 15 |
| Passed | 15 |
| Failed | 0 |
| Provider errors (not verified) | 0 |
| Verified | 15/15 |
| Pass rate (of verified) | 100.0% |
| Execution duration | 148.2 s wall (`time -p`); per case 4.6–21.2 s (GD06 comparison was the slowest) |
| Model calls / tool calls | 35 / 25 in total; 1–4 model calls per case |
| Token usage | 162,464 total tokens, reported by subAPI for every model call (none "unavailable") |
| Cost | Not measurable: no cost tracking exists (G7) |

**Errors seen during the run:**
- No agent errors.
- The two expected tool errors, GD11 `not_found` and GD12 `connection_error` (2 attempts), were printed to stderr as `run=… error=…` WARNING lines in the middle of the progress output. This confirms G11.
- The GD12 message also exposes the raw `urllib3` exception text, including host and port, in the trace error list.

**Not run:**
- `pytest -m live` (5 raw-loop cases). This is optional and was not part of the golden suite. It was left out to save subAPI allowance.

**Caveat:** this is a single live run. LLM behaviour and MFapi.in latency vary between runs. Friday 2026-12-04 saw 1–3 provider errors per full run from random MFapi.in hangs, and none occurred today. A 15/15 run does not show that the harness gaps above are absent: none of the golden cases exercises them (G10).

---

## 10. Status Update: Week 2 Day 2 (2026-12-16)

Sections 1–9 are the unchanged Day 1 baseline. This table records only what changed on Day 2, verified by the offline tests named in it (`tests/test_harness_reliability.py`, `tests/test_retry_policy.py`) and by the golden evaluation below. Details are in DECISIONS.md, "Week 2 Day 2 — Tool Reliability and Guardrails".

| # | Capability | Day 1 | Day 2 | Evidence |
|---|---|---|---|---|
| 1 | Tool argument validation | Implemented (gaps) | **Implemented** | `maxLength`, `pattern`, `minimum`/`maximum`, a 2,000-character raw argument cap, integral floats, `argument` in errors (`test_invalid_arguments_are_rejected_before_any_http_call`, 14 cases) |
| 2 | Allowlisting / unknown tools | Implemented | **Implemented** | Registration also validates the name, schema and callable (`test_registry_refuses_to_register_invalid_tools`) |
| 4 | Model request timeout | Implemented | **Implemented** | `openai.Timeout(120, connect=10)` (`test_llm_timeout_configuration`) |
| 5 | Financial API timeout | Implemented | **Implemented** | Unchanged per attempt. The total for retries is now bounded by `RETRY_BUDGET_SECONDS` (`test_budget_bounds_total_time`) |
| 6 | Retry and exponential backoff | Partial | **Implemented** | `services/retry.py`: exponential backoff, jitter, cap, budget (`test_backoff_is_exponential_and_capped`, `test_retry_success_after_timeout_with_exponential_delays`) |
| 7 | HTTP errors and rate limits | Partial | **Implemented** | 429 → `rate_limited`, retried with `Retry-After` (MFapi.in). Alpha Vantage HTTP 429 → `rate_limited`. Eval classifier now treats MFapi.in 429 as a provider error (P8b) |
| 8 | Empty / malformed responses | Implemented | **Implemented** | `empty_response` added; search codes type-checked |
| 9 | Model endpoint failure | Partial | **Partial** | Classified errors, malformed completions and unique tool-call IDs are done (`test_llm_failures_are_classified_with_safe_messages`, `test_llm_malformed_completion_is_model_bad_response`). **`finish_reason="length"` is still accepted (G4)** |
| 11 | Duplicate tool-call prevention | Missing | **Partial** | Repeats of *failed* calls are blocked (`test_repeated_failed_call_is_blocked_in_the_graph`). Repeats of successful calls still run (G3) |
| 12 | Tracing and structured logging | Partial | **Partial** | Events, attempts in the trace, a failure classification, and the trace saved on crash are done. Logs are still free text without JSON (G7) |
| 15 | Error reporting / graceful failure | Partial | **Implemented** | `internal_error` status, safe user messages, categories and `retryable` (`test_unexpected_exception_ends_run_gracefully_and_saves_trace`) |
| 16 | Failure-scenario eval coverage | Partial | **Partial** | 76 offline reliability tests added. Golden cases are unchanged; no new live failure cases yet |

Unchanged: 3 (step limits: no tool-call caps or run deadline, G2), 10 (context budget, G9), 13 (latency), 14 (no cost tracking).

**Day 1 probes rerun after the changes:**

| Probe | Result |
|---|---|
| P3 (unexpected exception) | Fixed: `internal_error`, trace saved |
| P4 (malformed completion) | Fixed: `model_bad_response` |
| P7 (5,000-character query) | Fixed: rejected |
| P8 (MFapi.in 429) | Fixed: `rate_limited`, retried |
| P1 (identical successful calls) | Still open |
| P2 (30 calls in one turn) | Still open |
| P5 (`length` accepted) | Still open |

**Updated gap status:**
- G1: closed.
- G6: closed.
- G8: closed, apart from the per-request total timeout.
- G11: user-facing text fixed; the duplicate stderr warnings remain.
- Still open: G2, G3 (successful repeats), G4 (truncation), G5, G7 (JSON logs, cost), G9 and G10 (live failure cases).

**Golden evaluation after Day 2:** Run on 2026-12-16 against live subAPI, MFapi.in and Alpha Vantage (`traces/evals/results_20261216_140351.json`, git-ignored). 15 total: 15 passed, 0 failed, 0 provider errors, so 15/15 were verified. It took 161.8 s wall time (Day 1: 148.2 s) and used 185,650 tokens (Day 1: 162,464). No golden case or check was changed. This shows subAPI accepts the new schema keywords and the prompt line. In the traces, GD12 shows two `connection_error` attempts (`retry`, then `give_up_retries_exhausted`) with category `provider`, and GD11 shows category `data` after one attempt. This is a single run; the higher token count and latency are within normal run-to-run variance, but they were not measured over repeated runs.

---

## 11. Status Update: Week 2 Day 3 (2026-12-16)

Verified by `tests/test_execution_control.py` (31 tests) and the golden evaluation below. Details are in DECISIONS.md, "Week 2 Day 3".

| # | Capability | After Day 2 | After Day 3 | Evidence |
|---|---|---|---|---|
| 3 | Maximum execution steps | Partial | **Implemented** | Tool calls per turn and per run, stock calls per run, and a run deadline, in addition to the model-call limit (`test_tool_calls_per_turn_are_capped_and_every_call_gets_a_result`, `test_tool_calls_per_run_are_capped`, `test_stock_calls_have_their_own_limit`) |
| 9 | Model endpoint failure | Partial | **Implemented** | `finish_reason` `length` / `content_filter` → `incomplete_response`; a missing finish reason is traced (`test_truncated_answer_is_not_presented`, `test_missing_finish_reason_is_accepted_but_traced`) |
| 10 | State and context management | Partial | **Partial** | One `RunControl` per run, isolated across concurrent runs (`test_concurrent_runs_have_isolated_state`). **There is still no context or token budget (G9) and no multi-turn memory** |
| 11 | Duplicate tool-call prevention | Partial | **Implemented** | Failed repeats are blocked (Day 2). Successful repeats are served from the per-run cache (`test_identical_successful_call_is_served_from_cache`) |
| 12 | Tracing and structured logging | Partial | **Partial** | `summary.execution` counters, plus cache, limit, deadline and finish-reason events. Logs are still free text, not JSON |
| 13 | Latency measurement | Implemented | **Implemented** | Plus eval `--repeat` latency mean, median, min and max |
| 16 | Failure-scenario eval coverage | Partial | **Partial** | Offline coverage extended. `--repeat` exists for variance. Still no new live failure cases |

**Gap status after Day 3:**
- G2 (tool fan-out, run budget): **closed.** The deadline is cooperative; see the limits below.
- G3 (repeated successful calls): **closed**, through the per-run cache.
- G4 (truncation, tool-call IDs): **closed.**
- **Still open:**
  - G5 (runtime grounding check);
  - G7 (JSON logs, cost tracking);
  - G9 (context and token budget);
  - G10 (live failure cases, and measured pass@k);
  - G11 (duplicate stderr warnings).

**Known limits of the Day 3 changes:**
- **The deadline does not interrupt an operation in flight.** That operation is bounded by its shortened timeout, and `requests` timeouts apply per connect and per read.
- **Truncated answers are not retried or continued.**
- **Cache hits count towards the per-run tool-call limit.** This is by design.
- **Execution control applies only to the LangGraph agent.** The raw loop is intentionally unchanged.

**Golden evaluation after Day 3:** Ran once on 2026-12-16 against live subAPI, MFapi.in and Alpha Vantage (`traces/evals/results_20261216_141830.json`, git-ignored). 15 total: 15 passed, 0 failed, 0 provider errors (15/15 verified). It took 149.1 s wall time and used 178,364 tokens. Across the 15 cases there were 25 admitted tool calls, 0 limit rejections, 0 cache hits and no deadline hits, so the new limits did not interfere with any golden case. No golden case or check was changed. A deliberately small live check of `--repeat` (`--ids GD09 --repeat 2`, no tools, so no provider quota) passed 2/2: latency mean and median 7.0 s, min 6.6 s, max 7.4 s, 4,382 mean tokens as reported by subAPI (`results_20261216_141844.json`). No larger repeated batch was run.

---

## 12. Status Update: Week 2 Day 4 (2026-12-16)

Verified by `tests/test_observability.py` (54 tests), a live `--repeat 3` experiment on 5 cases and a full golden run. Details are in DECISIONS.md, "Week 2 Day 4".

| # | Capability | After Day 3 | After Day 4 | Evidence |
|---|---|---|---|---|
| 10 | State and context management | Partial | **Implemented** (single-question scope) | Per-run context budget (estimated tokens), value-preserving compaction of older tool results, pairing preserved, `context_limit_exceeded` stop (`test_context_over_budget_compacts_old_tool_results_only`, `test_tool_call_and_result_pairing_survives_trimming`, `test_context_limit_error_when_safe_trimming_is_impossible`, `test_context_state_is_isolated_between_runs`). Multi-turn memory is still out of scope by design |
| 12 | Tracing and structured logging | Partial | **Implemented** | JSON or text log lines with consistent fields and `run_id`, redaction, one warning per failure (`test_json_log_lines_are_valid_json_with_required_fields`, `test_secrets_are_redacted_from_log_lines`, `test_one_warning_per_failed_tool_call`). Live golden stderr: exactly one structured warning for each of GD11 and GD12 |
| 13 | Latency measurement | Implemented | **Implemented** | `--repeat` now also reports model and tool calls, tokens, cache, retries and grounding per case |
| 16 | Failure-scenario eval coverage | Partial | **Partial** | Run-to-run variation measured (5 cases × 3). Still no new live failure cases |
| — | Token usage and cost | (not in the Day 1 table) | **Usage implemented; cost estimate available but unconfigured** | `summary.usage` holds the reported tokens across calls. Cost only with configured pricing for the exact model id. subAPI reports `model: "claude"`, so no price is assumed and cost is "unavailable" in all live runs |
| — | Answer grounding | (G5) | **Warn-only heuristic** | `summary.grounding` (verified, potential mismatch, unverifiable); the answer is never changed. 45 historical golden answers: 213 verified, 1 genuine mismatch, 3 unverifiable. Day 4 live runs: 162 verified, 0 mismatches |

**Gap status after Day 4:**
- **G5 (grounding): partially closed.** There is a warn-only heuristic check, but nothing blocks or corrects an answer.
- **G7 (observability, cost): closed for logging and usage.** Cost needs manually configured, sourced pricing.
- **G9 (context budget): closed.** It is based on an estimate, not a tokenizer count.
- **G10 (variation): measured on a small sample.** Too small for pass@k claims.
- **G11 (duplicate warnings): closed for the LangGraph agent.** The raw loop keeps its Week 1 logging.

**MFapi retries:** keep `MFAPI_MAX_RETRIES=1`. None of today's 66 MFapi HTTP attempts failed apart from GD12's deliberate outage, and neither did the Day 2–3 traces.

**Live results:**
- `--repeat 3` on GD09, GD01, GD03, GD05 and GD06: 15/15 passed, latency mean 13.4 s (median 11.6 s, range 6.7–23.8 s), 211,860 input and 12,817 output tokens.
- Golden run: 15/15 passed in 158.2 s, with 158,374 input and 9,767 output tokens and a peak context estimate of 6,249 tokens (no trims).
- No golden case or check was changed.

---

## 13. Final Status: Week 2 Completion (2026-12-16)

Every status below is backed by code and by at least one offline test, with live evidence where stated. Details are in DECISIONS.md, "Week 2 — Harness Engineering Completion", and in WEEK2_COMPLETION_REPORT.md.

| # | Capability | Day 1 | Final | Evidence |
|---|---|---|---|---|
| 1 | Tool argument validation | Implemented (gaps) | **Implemented** | Type, required, `additionalProperties`, `maxLength`, `pattern`, range and a raw-size cap, all before any HTTP call. P7: 0 HTTP requests (`test_invalid_arguments_are_rejected_before_any_http_call`) |
| 2 | Tool allowlisting / unknown tools | Implemented | **Implemented** | `unknown_tool`, and registration is validated. An injected `delete_portfolio` call is rejected (`test_a_model_that_obeys_the_injection_is_contained`) |
| 3 | Maximum execution steps | Partial | **Implemented** | 8 model calls, 6 tool calls per turn, 15 per run, 3 stock calls, 180 s cooperative deadline, plus loop detection and per-run token/cost budgets (`test_execution_control.py`, `test_week2_completion.py`). P2: 6 HTTP requests out of 30 calls |
| 4 | Model request timeout | Implemented | **Implemented** | `Timeout(120, connect=10)`, shortened to the time left in the run (`test_llm_timeout_configuration`, Scenario B) |
| 5 | Financial API timeout | Implemented | **Implemented** | Per-attempt timeouts plus `RETRY_BUDGET_SECONDS`, each attempt bounded by the time left (Scenarios B and C) |
| 6 | Retry and exponential backoff | Partial | **Implemented** | `services/retry.py`: backoff, jitter, cap and budget. MFapi retries 1 (evidence: 0 transient failures in about 125 requests); Alpha Vantage 0 (quota); model 0 (`test_retry_policy.py`) |
| 7 | HTTP errors and rate limits | Partial | **Implemented** | 429 → `rate_limited`, `Retry-After` honoured up to a cap. P8 |
| 8 | Empty / malformed responses | Implemented | **Implemented** | `empty_response`, `unexpected_response`, `not_found`; search codes are type-checked |
| 9 | Model endpoint failure | Partial | **Implemented** | Classified `LLMServiceError`s, `model_bad_response` (P4), `incomplete_response` (P5). Scenario G (model endpoint unreachable, offline test) with no leaked secrets |
| 10 | State and context management | Partial | **Implemented** (single-question scope) | One `RunControl`, `ContextManager` and trace per run. Estimated-token budget with value-preserving compaction, `context_limit_exceeded` (Scenario A). No multi-turn memory, by decision (DECISIONS, completion entry §2.8) |
| 11 | Duplicate tool-call prevention | Missing | **Implemented** | Failed repeats: `FailedCallGuard`. Successful repeats: per-run cache, then `repeated_call`, then `loop_detected`. P1: 1 HTTP request and a stop after 4 model calls, previously 8 HTTP requests (`test_identical_calls_repeated_without_progress_stop_the_run`) |
| 12 | Tracing and structured logging | Partial | **Implemented** | JSON trace always saved (P3). JSON/text logs with `run_id`, redaction, one warning per failure (`test_observability.py`). Logs go to stderr only (limitation) |
| 13 | Latency measurement | Implemented | **Implemented** | Per call, per run, and `--repeat` statistics |
| 14 | Token usage and cost tracking | Partial | **Implemented for usage; cost Partial** | Reported tokens aggregated, plus the `MAX_RUN_TOKENS` budget. Cost (run total, per call, `MAX_RUN_COST`) works with configured pricing (`test_cost_per_model_call_only_with_pricing`) but is **unavailable in live runs**: subAPI reports `claude`, which does not identify a price. Awaiting a model and price source |
| 15 | Error reporting / graceful failure | Partial | **Implemented** | 11 run statuses. Every non-`completed` status gives a safe message without figures and saves the trace |
| 16 | Failure-scenario eval coverage | Partial | **Implemented** (single-run live) | Offline: Day 2–5 suites, scenarios A–H, loop/budget/injection tests. Live golden set grown from 15 to 28 with edge cases and 3 simulated harness stops. Small `--repeat` sample (5 cases × 3), so no pass@k claim |

**Summary:** 15 implemented, 1 partial (14: cost has no live price), 0 missing.

**Beyond the Day 1 table:**
- **Answer grounding (G5):** a heuristic; confirmed NAV/price mismatches are blocked. It does not check text claims.
- **Prompt-injection containment:** implemented and tested offline and with one live check.

**Gap status:**
- G1–G4, G6–G9 and G11: closed.
- G5: closed for numbers (heuristic).
- G10: a single live run per case plus a small repeat sample; pass@k is deferred to Week 3.
