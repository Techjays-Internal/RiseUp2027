# Decisions

## 2026-12-01: Problem choice

**Decision:** Build WarrantyLens, a supplier warranty recovery agent.

**Why:** Clear business value (recovering money already spent on repairs). Large manufacturers have enterprise tools for this, but those need clean data; mid-size manufacturers with messy warranty data are underserved. The problem genuinely needs an agent: multi-step lookups, missing data and exceptions.

## 2026-12-01: Synthetic data and invented supplier names

**Decision:** Use synthetic claims, vehicles, parts, suppliers and contracts.

**Why:** Results must be reproducible on any machine, and no real company data is available or needed.

## 2026-12-01: Human approval before any recovery claim is sent

**Decision:** The agent drafts recovery claims; a human approves each one before it goes to a supplier.

**Why:** Sending a claim to a supplier is a business action with real consequences. A wrong claim damages the supplier relationship.

## 2026-12-01: LLM decides the path, tools do exact work

**Decision:** Date checks, contract rules and money calculations live in tools (code), not in the model.

**Why:** These have exact answers. Code is accurate and costs no tokens; the model is used for messy notes, choosing the next step and handling exceptions.

## 2026-12-01: Python with an OpenAI-compatible endpoint

**Decision:** Python, using the OpenAI SDK against an OpenAI-compatible endpoint configured in `.env`.

**Why:** Python is fast to build in and common for agent and eval work. An OpenAI-compatible endpoint keeps the model provider swappable through configuration only.

## 2026-12-03: Synthetic data model and the duplicate case

**Decision:** Data lives in `data/*.json`: claims, vehicles with build records, parts with suppliers and contracts, and a recovery ledger. A duplicate is the same repair (same vehicle, part and failure date) as a ledger entry, so README example 5 now uses W-1005 (a resubmission of the already recovered W-0950) instead of "W-1001 submitted again".

**Why:** "W-1001 submitted again" needed two different answers for the same input depending on hidden state, which makes evals non-reproducible. Matching on the repair itself is also closer to how a real resubmission looks (a new claim ID for the same repair).

## 2026-12-03: Tools take IDs and compute everything exact

**Decision:** Four tools: `get_claim`, `get_vehicle_build`, `check_recovery_history`, `check_supplier_contract`. Tools take a claim ID and part number and look up the facts themselves. `check_supplier_contract` returns a status (`COVERED`, `OUTSIDE_WINDOW`, `IN_HOUSE_PART`, `NO_CONTRACT`, `UNKNOWN_PART`) plus the window and amount owed (parts + labour capped by contract).

**Why:** If the model has to copy dates and costs between steps it can mistype them. Passing only IDs leaves the model nothing numeric to get wrong. A window ends on the same day-of-month `coverage_months` after the sale date; a failure after that date is outside.

## 2026-12-03: Raw loop first (Tuesday)

**Decision:** `experiments/raw_loop.py` is a hand-written loop over the OpenAI SDK with two tools and `MAX_STEPS = 6`. It is kept for comparison; it is not the agent.

**What was tedious to hand-roll:**
- JSON schemas for each tool, written by hand and kept in sync with the Python signatures.
- Echoing the assistant's `tool_calls` message back exactly, then one `tool` message per call ID.
- Parsing tool arguments from JSON, with nothing validating them before the function runs.
- No structured final answer: the result is free text, so checking it in an eval would need parsing.
- No retry when the model returns bad arguments or a bad answer.
- Token and latency bookkeeping done by hand on every call.

## 2026-12-03: SubAPI constraints shape the client code

**Decision:** Every tool and the output schema are built with strict mode off, `parallel_tool_calls` is false, and no sampling parameters (`temperature`, `max_tokens`) are sent. The OpenAI client uses `max_retries=0`.

**Why:** SubAPI emulates function calling and returns 400 for `strict: true`, for sampling parameters and for `tools` combined with `response_format`. Its README asks clients not to retry, because retries spend subscription allowance. One tool call per step also keeps the trace linear and easy to read.

## 2026-12-03: Framework choice: PydanticAI

**Options shortlisted** against this problem's needs (works with a Chat Completions-only gateway, returns a validated structured decision, exposes per-call tokens and latency, small footprint):

| Option | Result |
|---|---|
| OpenAI Agents SDK | Spiked (`experiments/spike_openai_agents.py`). Tools worked after `strict_mode=False`. Structured output failed: it sends `response_format` together with `tools`, which SubAPI rejects with 400. Working around it means a hand-made "final answer" tool and a stop rule. Its built-in tracing exports to OpenAI by default and had to be disabled. |
| PydanticAI | Spiked (`experiments/spike_pydantic_ai.py`). Tools and structured output both worked after `strict=False`, because it returns structured output as a tool call. Each response carries usage and duration, so traces come from its message history. |
| LangGraph | Shortlisted, not spiked. Its strength is explicit graphs, branching and persisted state; this agent is a single tool loop for now, so the extra dependencies (LangChain core + LangGraph) buy little this week. Worth revisiting if the flow needs human-in-the-loop pauses or checkpoints. |

**Decision:** PydanticAI (`pydantic-ai-slim[openai]`, pinned in `requirements.txt`).

**Trade-offs accepted:** the API moves fast, so the version is pinned. SubAPI does not validate schemas, so PydanticAI does it: an invalid decision is sent back to the model with the error (`retries=2`), which costs extra model calls when it happens.

## 2026-12-03: Evals and the grounding check

**Decision:** 14 eval cases in `evals/cases.json`, one per behaviour that matters (happy path, missing part number, window edge one day late, accident, neglect, duplicate, no contract, in-house part, vague note, unknown claim, unknown part, an instruction hidden in the note). A case passes only on an exact match of decision, reason code, part, supplier and amount, plus a clean grounding check. The grounding check in code rejects any reason, supplier or amount not backed by a tool result in the same run.

**Why:** Exact checks are crude but cheap and unambiguous. The grounding check turns "every value comes from tool results" from a prompt request into something the code verifies on every run, in the evals and in normal use.

## 2026-12-03: Week 1 reflection

**Result:** 14/14 eval cases passed on the first full run (average 66 s, 4 model calls and about 15k tokens per claim) and again on a second full run on 2026-12-04 (average 49 s, about 14k tokens). No failures to fix this week. Two runs are still a small sample, because model output varies between runs. Output from the second run is saved in `evidence/`.

**What the framework made easy:** tool schemas from the Python function signatures and docstrings, a validated structured decision (Pydantic) with automatic retry when the model returns an invalid one, a request limit instead of a hand-written max-steps counter, and per-call usage and duration on every response, which the trace is built from.

**What got in the way:** strict schemas are on by default and SubAPI rejects them, so every tool and the output had to opt out. Per-tool latency and results are not in the message history in a convenient form, so tools are wrapped to log them. The library prints a promotional banner unless `PYDANTIC_AI_NO_BANNER=1` is set.

**Known limits:** about 1 minute per claim through SubAPI, most of it gateway and CLI overhead per call. The "not a supplier fault" judgment relies on the model reading the note, with only two eval cases covering it. Data is a small synthetic set.
