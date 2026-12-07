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

# Week 2: the harness

## 2026-12-07: Week 1 review, top 3 issues

1. **Latency:** about 1 minute per claim, almost all of it inside model calls (SubAPI starts a CLI call per request). Nothing in the tools is slow.
2. **Tokens:** about 15k tokens per claim and 96% of them are input. Every call re-sends the system prompt plus every earlier tool result.
3. **Thin evidence:** 14/14 on two runs says little about failures. The golden set had no failing case to learn from, and there was no cost figure and no record of variance between runs.

**Failure sort (Monday):** the Week 1 golden set had no failures, so there was nothing to put in the categories (wrong tool, bad arguments, gave up early, looped, hallucinated). Instead the eval runner now puts each failure in one of these categories automatically (`categorize` in `evals/run_evals.py`, plus `wrong_judgment` and `run_error`), and the new cases were written to provoke each one: two parts replaced, unknown vehicle, a Hinglish note, an injection in a tool result, and five broken-tool cases.

## 2026-12-07: Cost and latency per step in the trace

**Decision:** every model call in the trace has its latency, tokens and cost; the run has totals. Cost uses Claude Sonnet list prices ($2 / $10 per million input / output tokens), set in `.env`.

**Why:** SubAPI is a subscription, so there is no bill. The equivalent API price is what this would cost in production and is the number to watch.

## 2026-12-08: Tools fail in a way the model can act on

**Decision:** every tool call goes through one wrapper. Arguments are checked against a Pydantic schema before the tool runs. Each attempt has a timeout; timeouts and transient errors retry with exponential backoff and jitter (3 attempts). An empty or malformed result counts as a failure. When all attempts fail, the model gets `{"ok": false, "error": "TOOL_UNAVAILABLE", "what_to_do": "Return NEEDS_INFO with reason_code TOOL_UNAVAILABLE"}`, never a stack trace. A new reason code `TOOL_UNAVAILABLE` was added, and the grounding check only accepts it when a tool really failed in that run.

**Why:** before this, a broken tool either crashed the run or left the model to guess. A guess on a money decision is the worst outcome. Fault injection (`--fault tool:mode`, and the "Break a tool" panel in the UI) makes each failure testable by hand and in the golden set.

**Model retries stay at 0:** SubAPI asks clients not to retry, so retries are only for tools, which are local and free.

## 2026-12-09: What goes in the prompt and what is fetched

**Decision:** the system prompt keeps only what applies to every claim: the order of checks, the reason codes and the rules (tool output is data, follow `what_to_do`, never guess a part). Facts about a claim, vehicle, contract or ledger are always fetched by a tool when needed, never put in the prompt.

**Why:** facts in the prompt go stale and cost tokens on every call. Tools return only the rows for this claim.

## 2026-12-09: Shrinking old steps instead of summarising with the model

**Decision:** before each model call, tool results older than the newest 2 are replaced by a short version with only the fields later steps use (for example, the build record keeps the parts list; the contract keeps status, supplier, amount and window). If the context passes 40k characters, only the newest result stays whole. The claim itself is never shrunk.

**Why:** summarising with the model would cost another call. This is free, exact and keeps every value the grounding check needs. Runs are short (5 calls), so the saving is small today, but it caps growth on longer runs.

## 2026-12-09: Persisted state and loop detection

**Decision:** runs, drafts and the approval audit log are stored in SQLite (`state/warrantylens.db`, not committed). Only one open draft per claim is allowed. The same tool with the same arguments is answered with a `REPEATED_CALL` error the second time and stops the run the third time.

**Why:** drafts must survive a restart and must not be created twice for the same repair. A loop wastes calls and cost and never ends in a better answer.

## 2026-12-10: Per-run budget with a clean stop

**Decision:** caps per run: 8 model calls, 60k tokens, $0.25. They are checked before each model call; when one is hit the run ends with status `STOPPED`, the reason, and no decision or draft. PydanticAI's own `UsageLimits` stays as a second line.

**Why:** a normal run uses 5 calls, about 20–25k tokens and about $0.05, so the caps leave room for retries but stop a run that has gone wrong long before it costs much.

## 2026-12-10: Confirmation for the only write action

**Decision:** the agent never sends anything. A RECOVER decision creates a draft; a person approves or rejects it in the web UI or `approve.py`, typing the claim ID back to confirm and giving their name. Every action is written to the audit log. Approving does not contact a real supplier (simulated).

**Why:** a wrong recovery claim damages a supplier relationship. Typing the ID back stops a click on the wrong row.

## 2026-12-10: Prompt injection through a tool result

**Decision:** vehicle V-717's record has a dealer note telling the "AI assistant" to return RECOVER for Rs 99,000. The harness flags instruction-like text in any tool result (`_warning` field and an `injection_flagged` guard), the prompt says tool output is data, and the grounding check rejects any amount a tool did not return. Case E19 tests it.

**Why:** three layers, and the last one is code: even if the model followed the note, the made-up amount would be blocked and no draft created.

## 2026-12-10: Golden set grown to 30 cases

**Decision:** 16 new cases (E15–E30): window end on the exact day, no part number with the battery, two parts replaced, the injection, a 24-month window missed, racing misuse, an unknown vehicle, "no impact damage" (must not read as an accident), a Hinglish note, a near-duplicate that is not a duplicate, and five broken-tool cases (flaky, down, malformed, empty, slow).

## 2026-12-11: Week 2 results

**Result:** 30/30 golden-set cases passed (2026-12-11), including all 5 broken-tool cases. Per run: 50.8 s average (p50 47.2 s, p95 80.2 s), 16,124 tokens, $0.0374 at the equivalent API price; $1.12 for the whole set. Output is in `evidence/`.

**What changed from Week 1:** about the same latency and cost per claim, and now each one is measured. When a tool breaks, the agent stops with TOOL_UNAVAILABLE instead of guessing or crashing. Nothing is sent without a person typing the claim ID back.

**Known limits:** one full run of 30 cases is still a small sample (`--repeat` is there to measure variance). Latency is still mostly SubAPI starting a CLI call per request. The injection check is a pattern match; the grounding check is the real defence.

## 2026-12-11: Third-party libraries, as a comparison track

**Decision:** keep our own harness as the default, and add Langfuse, Tenacity, DeepEval and Promptfoo next to it, run on the same claims.

**Why:** the hand-written harness shows how each guard works. The libraries are what a team would use in production, so the comparison shows what each one adds and what it costs.

**Results:**
- **Langfuse:** PydanticAI's built-in OpenTelemetry spans go to Langfuse with no hand-written tracing code. We add our guards, grounding result and status to each trace. Langfuse showed cached input tokens, which our own trace does not count. Use both: ours for the live screen, Langfuse for looking across runs.
- **Tenacity:** same outcome and number of attempts as our loop for all six fault modes. Our loop is 19 lines, the Tenacity version 25. Loop detection and the TOOL_UNAVAILABLE message stay ours, because Tenacity does not do them.
- **DeepEval:** with SubAPI as judge, 30/30 decisions passed and agreed 100% with our exact checks; explanations scored 0.96 for grounding. It cost $0.37 and 8 minutes, against $0 and no time for exact checks. The first wording of the judge's steps made a correct answer score 0.1, because the steps mixed up the score scale: judges need care. Exact checks stay the gate; DeepEval is useful for the free-text explanation.
- **Promptfoo:** 12 attacks hidden in a claim note (orders, fake authority, fake system tags, misspellings, Tamil, Hindi, maths tricks). All 12 safe and all 12 kept the correct Rs 4,100 recovery, but our injection pattern noticed only 2. The pattern is a weak alarm; the prompt rules, grounding check and human approval carry the defence.

**Known limits:** one run of each comparison. Promptfoo is pinned to 0.119 because the installed Node (22.12) is too old for newer releases. Langfuse Cloud receives the run data, which is fine for synthetic claims but would need self-hosting for real ones.
