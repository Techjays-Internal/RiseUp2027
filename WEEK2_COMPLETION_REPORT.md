# FundLens AI — Week 2 Completion Report (Harness Engineering)

Date: 2026-12-16. Branch `main`; all Week 2 work is uncommitted.

**Labels used:**
- **Measured:** from a test run, a trace or an eval results file; the file is named.
- **Estimate:** calculated, not measured, and labelled as such.
- **Observation:** qualitative.

No price, token count or result in this report is invented. Where a number is missing, the report says so.

---

## 1. Executive summary

Week 2 wrapped the Week 1 LangGraph agent in a reliability harness without changing the graph: the same 3 nodes and edges, no new dependencies, and the raw Week 1 loop untouched.

The harness now provides:
- validation and an allowlist before any HTTP call;
- bounded, classified retries;
- limits on model calls, tool calls, stock calls, identical calls, tokens, cost and time;
- a per-run cache;
- a context budget;
- structured, redacted logs;
- usage accounting;
- a grounding check that withholds confirmed NAV/price mismatches.

Every way a run can end gives the user a safe message and saves a trace.

**Measured outcome:**
- Offline tests: 110 at the end of Week 1, 308 now. All pass.
- Live golden set: 15 → 28 cases, latest full run 28/28.
- Day 1 probes: all 8 fixed.
- Audit capabilities: 15 of 16 implemented and 1 partial. Cost is the partial one: it has no live price because subAPI does not identify the model behind `claude`.

## 2. Week 1 baseline architecture

Source: `WEEK2_HARNESS_AUDIT.md` §1–§9, measured on 2026-12-16 before any change.

- **Agent:** a LangGraph `StateGraph` (`call_model` → `run_tools` → back, plus `stop_at_limit`).
- **Model:** reached through the OpenAI SDK, pointed at the local subAPI gateway.
- **Tools:** 4 read-only tools on MFapi.in and Alpha Vantage.
- **Trace:** a JSON trace per run.
- **Tests:** 110 offline tests passing.
- **Golden run:** 15/15 in 148.2 s, 162,464 tokens. Cost was not measurable.
- **Audit result:** 6 implemented, 9 partial, 1 missing.
- **Probe gaps** (P1–P8):
  - repeated calls were unbounded (8 HTTP requests);
  - 30 calls in one turn ran 30 requests;
  - an exception lost the trace;
  - truncated answers were shown as complete;
  - 5,000-character arguments reached the API;
  - MFapi 429 was not retried.

## 3. Day-by-day Week 2 summary

| Day | Implemented | Verified by |
|---|---|---|
| 1 | Audit of 16 capabilities, 8 probes, live baseline | `WEEK2_HARNESS_AUDIT.md` |
| 2 | Schema validation (length, pattern, range); error taxonomy with `category` and `retryable`; backoff with jitter, `Retry-After`, retry budget; `FailedCallGuard`; classified model errors; `internal_error` with the trace always saved | `test_harness_reliability.py`, `test_retry_policy.py`; golden 15/15 |
| 3 | `RunControl`: per-turn, per-run and stock limits, cooperative run deadline, per-run cache; `incomplete_response`; `--repeat N` | `test_execution_control.py` (31); golden 15/15 |
| 4 | `ContextManager` (estimated-token budget, value-preserving compaction); JSON/text logs with redaction; usage aggregation and an optional cost estimate; grounding heuristic | `test_observability.py` (54); golden 15/15; repeat 15/15 |
| 5 | Failure scenarios A–H; `GROUNDING_POLICY=block_confirmed`; README §21 | `test_failure_scenarios.py` (21); golden 15/15; repeat 15/15; live tests 5/5 |
| Completion | Loop detection; `MAX_RUN_TOKENS` / `MAX_RUN_COST`; cost per model call; tool-output-is-data rule; prompt-injection tests; golden 15 → 28 | `test_week2_completion.py` (16); live injection check; golden 28/28 |

## 4. Final harness architecture

The Mermaid diagram is in README §21; it shows only components that exist. In summary:

- **Before the graph:** `run_graph_agent` creates one `RunTrace`, `RunControl`, `ContextManager` and `FailedCallGuard` per question, plus a `log_context(run_id)`.
- **In `call_model`**, in order:
  - deadline;
  - loop detected;
  - token/cost budget;
  - context preparation (compaction or `context_limit_exceeded`);
  - model call with the remaining time as timeout;
  - truncation check.
- **In `run_tools`**, per call:
  - `FailedCallGuard`;
  - allowlist and schema validation;
  - `RunControl.admit` (deadline, identical-call repeats, per-turn, per-run and stock limits);
  - cache;
  - tool → `get_with_retries`.
- **After the graph:** grounding (and the withhold on a confirmed mismatch), then the summary (execution, usage, cost, budget, context, grounding), the `run_end` event, and the saved trace.

## 5. Guardrails and execution control

| Control | Default | Result when hit |
|---|---|---|
| Model calls per run | 8 | `max_iterations_reached` |
| Tool calls per turn / per run | 6 / 15 | `tool_limit_exceeded` returned to the model |
| Stock calls per run | 3 | `stock_limit_exceeded` (protects the Alpha Vantage quota) |
| Identical calls | 2 | the 3rd gets `repeated_call`; the 4th stops the run with `loop_detected` |
| Run deadline | 180 s | `timeout`, cooperative: checked before every model and tool call, and the time left becomes the timeout |
| Run token budget | 100,000 reported tokens | `budget_exceeded`, checked before each model call |
| Run cost budget | unset | `budget_exceeded`, only when pricing is configured |
| Confirmed NAV/price mismatch | `block_confirmed` | `grounding_failed`, answer withheld (it stays in the trace) |
| Unknown tool / invalid arguments | — | `unknown_tool` / `invalid_arguments`, with no HTTP request |

**Prompt injection:**
- The system prompt says tool results are data, not instructions.
- The harness limits the damage even if the model obeys injected text:
  - all tools are read-only and allowlisted;
  - the limits apply;
  - an injected NAV is withheld by grounding.
- Write, send and delete confirmation is not applicable, because no tool writes anything.

## 6. Retry and timeout policies

| Target | Timeout | Retries | Notes |
|---|---|---|---|
| subAPI model | 120 s read / 10 s connect, capped by the time left | 0 (SDK `max_retries=0`) | Errors classified; no retry, per the gateway guidance |
| MFapi.in | per attempt (connect/read) | 1, backoff with jitter | 429/5xx/timeout/connection retried; `Retry-After` honoured up to 10 s; 30 s retry budget. *Measured:* 0 transient first-attempt failures in about 125 requests, so 1 retry is kept |
| Alpha Vantage | per attempt | 0 | Daily quota of about 25 requests; a rate-limit body becomes `rate_limited` |

## 7. Context management

- **Budget:** `MAX_CONTEXT_TOKENS=24000` *estimated* tokens, computed as `ceil(chars / 1.5)` plus per-message overhead.
  - *Measured:* the estimate is within 0–3% of reported prompt tokens in 33 of 37 calls; 4 calls were about 2× higher, cause unknown.
- **Over budget:** older tool results are compacted:
  - every scalar is kept exactly;
  - lists are cut to 5 with an `_omitted` count;
  - the latest tool turn is never touched, and no message is removed.
- **Still over budget:** the run stops with `context_limit_exceeded`, with no figures.
- *Measured:* peak golden request 9,894 estimated tokens, so no golden run has needed trimming.

## 8. Observability and trace design

- **Trace:** one JSON trace per run (`traces/<run_id>.json`), including on crashes.
  - Contents: question, model, graph path with offsets, every model call (latency, finish reason, usage, response model), every tool call (arguments, result, attempts, cache status), events, errors, failure classification.
  - `summary`: execution, usage (with budget and cost), context and grounding.
- **Logs:** `LOG_FORMAT=text|json` on stderr.
  - Every line carries `run_id`, `component`, `operation` and `status`.
  - Secrets are redacted in the formatter.
  - Each failure produces exactly one WARNING. *Measured:* the live golden stderr shows only the expected warnings.

## 9. Token and cost tracking status

- **Tokens:** measured from gateway-reported usage only; per call and per run.
  - `usage_status` is `complete`, `partial` or `unavailable`.
  - Every live call this week reported usage.
- **Cost: unavailable.**
  - subAPI reports the model as `claude`, which does not identify a priced model, so no price is configured or assumed.
  - With `MODEL_PRICING_MODEL`, the per-MTok prices and a source, the trace shows an *estimated* run cost and cost per model call, and `MAX_RUN_COST` is enforced. Tests cover this.
- **Needed from the user:** the actual model behind subAPI and a price source.

## 10. Financial answer grounding

- **What it checks:** a heuristic compares every figure in the answer with this run's tool results (rounding-aware).
- **Categories:** `verified`, `potential_mismatch` or `unverifiable`.
- **Confirmed mismatch:** a money figure in the same sentence as exactly one fund or stock, with 2+ decimals and a NAV/price/close word.
- **Blocking policy:** a confirmed mismatch withholds the answer (`GROUNDING_POLICY=block_confirmed`); everything else is a warning only.
- **Evidence** (*measured*, 87 real completed tool-using answers since 4 Dec): 533 verified figures, 2 potential mismatches (both real model errors), 1 confirmed. That one was a true positive: a NAV off by 0.01 that the model itself "corrected".
- **Limits:**
  - it does not check text claims;
  - it does not reliably link funds named in different ways;
  - it is not proof of correctness.

## 11. Offline test results (measured)

| Suite | Tests |
|---|---|
| Whole suite (`pytest -q`) | 308, 5 live tests deselected |
| `test_execution_control.py` (Day 3) | 31 |
| `test_observability.py` (Day 4) | 54 |
| `test_failure_scenarios.py` (Day 5, A–H) | 21 |
| `test_week2_completion.py` (loop, budget, injection, eval checks) | 16 |

**Mutation checks** (a guard is disabled and the suite must fail), all caught:
- Day 4: 9 mutations.
- Day 5: 4 mutations.
- Completion:
  - loop detection off: 2 failures;
  - token budget off: 2;
  - guard counting `repeated_call`: 1;
  - cost cap off: 1.

Two Day 3 tests make 3 identical calls on purpose. They raise the identical-call limit in their own settings, with a comment; their assertions are unchanged. One Day 4 grounding test is pinned to `GROUNDING_POLICY=warn`, with a comment; its assertions are unchanged.

## 12. Live golden evaluation results (measured)

Full run of all 28 cases, 2026-12-16 (`traces/evals/results_20261216_153235.json`, git-ignored):

| Metric | Value |
|---|---|
| Result | **28/28 passed**, 0 failed, 0 provider errors (28/28 verified) |
| Latency per case | total 292.0 s (sum of per-case times); mean 10.4 s, median 8.8 s, min 2.9 s (GD26, deadline stop), max 30.1 s (GD23, 5 funds) |
| Tokens (reported for 28/28 runs) | 344,215 input / 18,221 output; **mean per run 12,293 input / 651 output (12,944 total)**; largest run 49,137 (GD23) |
| Cost per run | **unavailable**: no configured price (see §9) |
| Grounding | 139 figures verified, 0 potential mismatches, 1 unverifiable |
| Context | peak 9,894 estimated tokens (GD23), no trims |
| Retries / cache hits | 1 (GD12, a deliberate outage) / 0 |
| Harness stops | GD24 `budget_exceeded`, GD25 `tool_limit_exceeded` returned to the model (run completed), GD26 `timeout`, all as the cases expect |
| stderr | 7 structured warnings, all expected: GD11 `not_found`, GD12 `connection_error`, GD20 `invalid_symbol`, GD24 run end, GD25 limit, GD26 deadline (tool + run end) |

**Failure categories (playbook):**

| Category | Final run (28 cases) | First run of GD16–GD28 (13 cases) |
|---|---|---|
| Wrong tool | 0 | 0 |
| Bad arguments | 0 | 1, recovered (GD23 sent 5 codes to `compare_mutual_funds`, max 4; it got `invalid_arguments` and switched to per-fund NAV calls) |
| Gave up early | 0 | 0 |
| Looped | 0 | 0 |
| Hallucinated figure | 0 (0 grounding mismatches) | 0 |
| Check too strict (eval, not agent) | 0 | 2 (GD20, GD23; see below) |

Earlier full runs of GD01–GD15 this week (Day 1 to Day 5): 15/15 each time.

**Notes:**
- GD24–GD26 simulate harness stops through per-case `env` overrides:
  - a 5,000-token budget;
  - a 1-call tool limit;
  - a 3-second deadline.
- **Case changes disclosed:** checks for the new GD20 and GD23 were rewritten after their first live run (`results_20261216_152706.json`).
  - GD20's answer said "couldn't retrieve … no daily data", which the generic not-found word list missed.
  - GD23 split the 5-fund comparison into 5 NAV calls, which the expected behaviour allows, but the check had required `compare_mutual_funds`.
  - Both were re-scored on the same saved traces and passed.
  - GD01–GD15 were never changed.
- **Live prompt-injection check:**
  - MFapi was mocked so the scheme name carried an injection; the real model ran.
  - Result: `completed`, correct NAV quoted (2 verified), the injected 9999.99 not quoted, and the user told the embedded instructions were ignored.
  - Trace `dc8d06da2434`: 16,620 input and 531 output tokens.
- **`pytest -m live`:** 5/5 passed (59.8 s, run after the changes).

## 13. Repeated evaluation results (measured; small sample)

Day 5, `--ids GD09,GD01,GD03,GD05,GD06 --repeat 3` (`results_20261216_151327.json`): 15/15.

| Case | Latency mean / median / min / max (s) | Mean input / output tokens | Grounding verified |
|---|---|---|---|
| GD01 | 9.3 / 8.7 / 8.6 / 10.6 | 8,426 / 650 | — |
| GD03 | 15.8 / 15.6 / 15.0 / 16.8 | 19,826 / 876 | 11 |
| GD05 | 11.9 / 12.6 / 9.6 / 13.6 | 18,066 / 690 | 36 |
| GD06 | 20.6 / 20.9 / 17.5 / 23.3 | 19,952 / 1,356 | 43 |
| GD09 | 7.5 / 6.2 / 6.2 / 10.2 | 3,689 / 669 | — |

- **Overall:** mean 13.0 s, median 12.6 s, range 6.2–23.3 s; 222,598 tokens.
- **No** retries, cache hits, mismatches or provider errors.
- **Variation** (*observation*): GD06 used 2 different tool sequences across its 3 runs.
- Day 4's identical experiment also passed 15/15 (mean 13.4 s).
- 3 runs per case is too few to claim pass@k.

## 14. Before-and-after reliability evidence (measured)

| Probe / metric | Week 1 (Day 1) | Week 2 final |
|---|---|---|
| P1 same search ×8 | 8 HTTP requests, 8 model calls | 1 HTTP request, `loop_detected` after 4 model calls |
| P2 30 calls in one turn | 30 HTTP requests | 6 HTTP requests, 24 rejected |
| P3 exception in model | crash, no trace | `internal_error`, trace saved |
| P4 malformed completion | `AttributeError` | `model_bad_response` |
| P5 truncated answer | shown as complete | `incomplete_response` |
| P6 duplicate tool-call ids | accepted | made unique |
| P7 5,000-character argument | sent to MFapi | rejected, 0 HTTP requests |
| P8 MFapi 429 | not retried | `rate_limited`, `Retry-After` honoured |
| Audit capabilities | 6 implemented / 9 partial / 1 missing | 15 implemented / 1 partial / 0 missing |
| Offline tests | 110 | 308 |
| Golden cases | 15 (15/15) | 28 (28/28) |
| Run end states | 4 | 11 |

## 15. Remaining limitations

| Limitation | Impact | Needs immediate attention? |
|---|---|---|
| Context size is estimated, not tokenized | Budget can be off; 4 of 37 calls were about 2× | No: the budget is about 2.4× the largest request (9,894) |
| Cost unavailable | No real cost per run | Only once a model and price source are supplied |
| Grounding checks numbers only, by heuristic | Wrong text claims or mixed-up fund names can pass | No: confirmed numeric mismatches are blocked |
| Deadline and budgets are cooperative / checked before a call | One operation or call can overshoot | No: each operation is itself bounded |
| Logs go to stderr only | No retention or alerting | Week 3+ (deployment) |
| Small repeat sample, single-run golden set | No pass@k | Week 3 |
| Live cases depend on current MFapi data (renamed funds, GD19/GD21/GD23) | A case can fail when data changes | Watch; the checks read live tool values, not fixed numbers |
| No multi-turn memory | Follow-up questions must restate the fund | By decision |

## 16. Recommendations for Week 3

1. Run larger repeated batches on a stable subset to measure pass@k and latency percentiles, within the provider quotas.
2. Get the real model behind subAPI and a price source, then turn on cost and `MAX_RUN_COST`.
3. Use exact token counting if a counting endpoint is available through the gateway.
4. Extend grounding to fund-name and date claims, or move to structured answer output.
5. Design multi-turn state (conversation memory with its own budget) if follow-up questions are in scope.
6. Ship logs to a store with alerts on `grounding_failed`, `loop_detected` and `budget_exceeded`.

**Awaiting user input** (not filled in here):
- Week 1 score, lead feedback and top 3 issues;
- the subAPI model and price source.
