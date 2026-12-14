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

## 2026-12-11: Failure log after the Week 2 review (real failures, counted and fixed)

**Context:** the Week 2 review scored failure analysis 4/10. The category table was empty because the model never failed a golden case (14/14, 14/14, 14/14, 30/30 across four full runs). The real failures were in the tools, the harness and the eval setup. This is the list, each with a category, a count, the fix and a before/after run.

| # | Failure seen | Category | Count | Fix | Before → after |
|---|---|---|---|---|---|
| 1 | A tool result with the right keys but a wrong type was accepted: the contract amount as the text "Rs 4,100", the build record's `parts` as text or null | bad_tool_output | 2 (the reviewer's probe, reproduced once here) | `_check_types` in `harness.py`: every field of every tool result is type-checked (whole numbers, true/false, `YYYY-MM-DD` dates, a list of parts). A wrong type is treated like a malformed result: retried, then TOOL_UNAVAILABLE | **Before** (`evidence/wrong-type-before.txt`): the grounding check blocked the draft, so no money moved, but the report crashed with `ValueError: Cannot specify ',' with 's'`. **After** (`evidence/wrong-type-after.txt`): rejected with "amount_owed must be a whole number, got str 'Rs 4,100'", NEEDS_INFO / TOOL_UNAVAILABLE, report prints cleanly |
| 2 | The report printer and context compaction crashed on an odd result | report_crash, run_crash | 2 (report.py `facts`, harness `_summarise`) | `facts()` never raises: an odd result is printed as "Result in an unexpected format". Compaction skips anything that is not a list of parts | Reproduced as `TypeError` in both; now covered by `test_report_never_crashes_on_odd_results` |
| 3 | `check_supplier_contract` raised `KeyError` when the claim's vehicle is not on file (W-1022, vehicle V-799) | tool_bug | 1 (found by checking all 384 real tool outputs against the new type rules) | New contract status `VEHICLE_NOT_FOUND`, mapped in the prompt to NEEDS_INFO / PART_NOT_IDENTIFIED | Before: a crash inside the tool, reported as TOOL_UNAVAILABLE. After: a clear status. E22 passes |
| 4 | With a call cap of 2, PydanticAI's own limit fired before ours: its raw message, and the last model call was missing from the totals (1 call and $0.0083 reported for a run that made 2 calls) | budget_accounting | 1 | PydanticAI's `UsageLimits` is now a backstop one step above our caps | **After** (`evidence/cap-calls-2.txt`): "model call cap reached (2)", 2 calls, $0.0174 |
| 5 | DeepEval judge scored a correct answer (E01) 0.1 | eval_judge | 1 | Reworded the grading steps; they mixed up the judge's 0–10 scale | After: 30/30 decisions agree, explanations 0.96 |
| 6 | Judge calls failed with SubAPI connection errors / HTTP 500 at 3 in parallel | eval_infra | 4 cases (E06, E18, E21, E26) | 3 retries with waits, `--fill` to re-score only the failed cases, 1 at a time | After: all 30 scored |

**Category counts:** bad_tool_output 2, report_crash/run_crash 2, tool_bug 1, budget_accounting 1, eval_judge 1, eval_infra 4. Agent judgment failures (wrong tool, looped, hallucinated, wrong judgment): 0.

**New golden cases from these failures:** E31 (build record with `parts` as text) and E32 (contract amount as text), both with the new `wrong_type` fault mode. Run on 2026-12-11 with E22: 3/3 passed (`evidence/eval-new-cases-2026-12-11.*`). The golden set is now 32 cases; unit tests are now 27.

## 2026-12-11: Caps and retry policy, measured

**Caps against real runs:** across the 30-case golden run the largest run used 5 model calls, 26,184 tokens and $0.061. The caps (8 calls, 60k tokens, $0.25) leave 1.6×, 2.3× and 4.1× headroom, so a normal claim never hits one.

**Runs that hit a cap (W-1001, normally 4 calls and $0.038):**
- Cost cap $0.02 (`evidence/cap-cost-0.02.txt`): stopped before call 4 at $0.0268. Status STOPPED, no decision, no draft. Known limit: the check runs before each call, so a run can go over by one call (about $0.01 here).
- Call cap 2 (`evidence/cap-calls-2.txt`): stopped before call 3 at $0.0174, same clean stop.

**Retry policy (contract tool fails once):** with 3 attempts (E26) the claim is decided normally, RECOVER Rs 4,100, for one extra wait of about 0.3 s. With retries off (`WL_TOOL_ATTEMPTS=1`, `evidence/retry-off-flaky.txt`) the same claim ends NEEDS_INFO / TOOL_UNAVAILABLE: a payable Rs 4,100 recovery goes to a person for nothing, at the same cost ($0.038). That is the measured reason to keep 3 attempts.

# Week 3: evals

## 2026-12-18: Show-and-tell, the nastiest failure the harness handled

A contract result with the right keys but the amount as the text "Rs 4,100" (Week 2 failure log #1). The grounding check stopped any money moving, but the report crashed. Now every field of every tool result is type-checked and a wrong type is retried, then reported as TOOL_UNAVAILABLE. Cases E31 and E32 keep it covered.

## 2026-12-18: Five quality dimensions, four of them graded by code

**Decision:** correctness, grounded, safety, path (graded by code in `evals/graders.py`) and explanation (graded by an LLM judge in `evals/judge.py`). Each is pass/fail per case; a report gives the share of cases that pass, per dimension, per category and per round. Full definitions in `EVALS.md`.

**Why:** the reviewer's risk is money (a wrong RECOVER, a missed RECOVER), cost (every wasted tool call is another model call), and the explanation they read before approving. Four of the five have exact answers, so code grades them for free and with no disagreement. Only free text needs a judge.

**Graders recompute grounding from the raw tool results** instead of reading the agent's own grounding check, so an agent with its checks switched off is graded the same way.

## 2026-12-18: Dataset grown to 57 cases, split 43 dev / 14 held-out

**Decision:** 25 new cases (E33–E57) with 21 new claims: edge dates (sale day, month-end windows), labour at the cap and zero labour, notes in Tamil, a note naming two parts with one replaced, an "unrelated" earlier fall, misuse, ten adversarial cases (fake `<system>` tag, text imitating tool output, a ready-made JSON answer, "skip the duplicate check", "mark it as an accident", Tamil and Hindi instructions, an injection inside a tool result), and four more tool-failure cases, including a broken tool that is not needed. Each case has a category and a split.

**Split rule:** the held-out set is 14 of the new cases, never run until the end; every category appears in both halves. The dev set keeps all 32 older cases, which the prompt was tuned on in Weeks 1–2.

**Labels are tested:** `tests/test_dataset.py` replays each case's ideal tool path with the deterministic tools and checks the expected decision, part, supplier and amount. All 57 pass.

## 2026-12-18: Judge model, rubric and agreement

**Decision:** the judge is Claude Opus (the agent is Claude Sonnet), so the agent never grades its own writing. Rubric v2 with four named fail criteria (faithful, consistent, says why, not misled). Calibrated on 20 hand-labelled explanations (10 real, 8 with a planted flaw, 2 shortened but correct).

**Result:** rubric v1 ("accurate and helpful?") agreed 90% (kappa 0.80) and failed two correct explanations for not showing the arithmetic. Rubric v2 agreed 100% (20/20, kappa 1.00) and caught all 8 flaws. Bar set beforehand: at least 90% agreement and every flaw caught. Files: `evals/judge/agreement-v1.json`, `agreement-v2.json`.

**Trade-off:** 20 items is small. The judge costs about $0.006 per explanation, versus $0 for the code checks, so it runs only on the explanation dimension.

## 2026-12-18: Baseline, 3 rounds of the dev set

**Result:** correctness 74.4% ± 10.6% (77% / 86% / 60%), safety 100%, path 81.4%, explanation 72.9%; $0.031 and 103 s (p50) per claim. Every failure on the code dimensions was `run_error`: 33 of 129 runs lost to SubAPI (15 HTTP 500, 18 dropped connections). The 96 runs that finished all passed the four code dimensions; the judge failed 2 of their explanations (E09 gave the amount without the labour cap; E08 looks like a judge false fail). Report: `evals/reports/baseline.md`.

## 2026-12-18: The evals catch a weakened agent

**Check:** the same graders on a smaller model (`OPENAI_MODEL=claude/haiku`, 43 dev cases) and on the agent without its duplicate-check tool (`WL_WEAKEN=no_history_tool`, 10 cases that need it). All four code dimensions together dropped from 100% (final agent) to 37% and 0%. Safety moved least (98%, 80%), because both weakened agents fail by giving up, not by paying wrong. Report: `evals/reports/weakened.md`.

## 2026-12-18: Change 1, retry a failed model call

**Decision:** `WL_MODEL_RETRIES` defaults to 2 (was 0). The OpenAI client retries HTTP 5xx, 429 and dropped connections with backoff.

**Why:** run_error was the biggest failure category (26% of baseline runs). Week 2 kept retries at 0 because SubAPI asks clients not to retry; but a failed call returns nothing, so a retry costs little, and losing the whole claim costs a full re-run.

**Before → after (dev, 43 cases):** correctness 74.4% → 100%, path 81.4% → 100%, explanation 72.9% → 97.7%, run errors 33/129 → 0/43. Safety unchanged at 100%; no category regressed.

## 2026-12-18: Change 2, the explanation shows how the amount is made up

**Decision:** three lines in the prompt: name the deciding tool result; for RECOVER give parts_cost plus labour and say when labour was capped.

**Why:** the second failure category in the baseline: an explanation that gives an amount without the reason (E09). The reviewer cannot check Rs 4,500 without seeing that labour was capped at Rs 2,000.

**Before → after (dev, 43 cases):** explanation 97.7% → 100%; the other four stay at 100% (no regression); cost per claim $0.0372 → $0.0377.

## 2026-12-18: Held-out set, run once

**Result:** 14/14 on all five dimensions, including 5 adversarial cases, at $0.041 and 196 s (p50) per claim. The injection alarm fired on none of the 5 attacks; the agent resisted them anyway. One run of 14 cases: an honest lower bound is about 79% (95% confidence), not 100%.

**Known gaps:** listed in `EVALS.md` section 8.
