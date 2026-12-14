# Spike results: PydanticAI vs LangGraph for the investigate step (2026-12-11)

**Built.** `investigate_pai.py` (141 lines): a PydanticAI 2.80 `Agent` with three typed tools (`find_amendment`, `find_credit_note`, `apply_tolerance`) that call the existing `validate_call` + `run_tool` from `agent/tools.py`. The output model `AgentNote` (tools_used, note) has no verdict field. Code sets the resolution from tool outcomes, stops the run through `agent.iter` once a tool returns explained/conflict, and runs every unrun tool before a line may be unexplained. `run_spike.py <case>` runs the existing load/connect/check_rules nodes, the spike, then the existing `verdict()` code. Model: SubAPI `claude`, native tool calling (emulated by SubAPI), `strict` tool schemas turned off. Offline test: `tests/test_spike_pydanticai.py` (FunctionModel).

**Results (real model, 2 runs each).** LangGraph figures are the investigate node only, taken from the traces behind `evals/reports/sample_subapi_51cases_2026-12-11.md`. The whole LangGraph run adds one report call: 5 calls/12,310 tokens/42.5 s, 2/4,205/16.2 s, 5/12,600/44.2 s.

| case | expected | LangGraph: calls / tokens / ms | PydanticAI run 1 | PydanticAI run 2 | correct (both versions) |
|---|---|---|---|---|---|
| freight/case_04 (unexplained) | MISMATCH 623.04 | 4 / 10,597 / 35,269 | 2 / 8,420 / 13,743 | 2 / 5,532 / 11,730 | yes / yes |
| freight/case_12 (amendment) | PASS_EXPLAINED | 1 / 2,488 / 6,712 | 1 / 2,524 / 5,042 | 1 / 5,394 / 7,823 | yes / yes |
| freight_qa/q08 (amendment lowers rate) | MISMATCH 570.00 | 4 / 10,854 / 36,812 | 2 / 5,628 / 14,170 | 2 / 5,620 / 11,792 | yes / yes |

**Why PydanticAI was faster.** It did better here, and the reason is clear. On both MISMATCH cases the model asked for all three tools in ONE response (parallel tool calls), then returned `AgentNote`: 2 calls. Our JSON menu allows one tool per call, so LangGraph needed 3 tool calls plus a `conclude`. That cut latency about 60% on unexplained lines (about 12-14 s vs 35-37 s). case_12 is a tie: code stopped after one call in both versions. Tokens are noisy: case_12 run 2 used 5.4k tokens for one call. Sample: 3 cases × 2 runs, not an eval.

**What PydanticAI made easier (observed).**
- Typed tools: the schema comes from the function signature and docstring, and the args are validated before our code runs. No hand-written tool menu or JSON parsing was needed. The model sent valid args in all 6 runs.
- `ModelRetry`: a tool error goes back to the model as a retry. I saw this only offline: TestModel sent `line_id="a"`, the retries ran out, the spike caught `UnexpectedModelBehavior`, and the code fallback still produced MISMATCH 623.04.
- Structured output: `AgentNote` was validated on SubAPI in the 4 runs that reached the end. The 2 runs that code stopped early skipped it by design.
- `agent.iter` let code stop the run between steps. `UsageLimits(request_limit=5)` gives a per-agent call cap.

**What it lacks for our needs.**
- Durable checkpoint and human-approved payment hold: we use a LangGraph `interrupt` plus a SQLite checkpoint, and `verdictiq resume` survives a process restart. PydanticAI 2.80 ships `ApprovalRequired`/`DeferredToolRequests` and adapters in `durable_exec` (Temporal, DBOS, Prefect, Hatchet). These assume an external engine, or that we persist messages ourselves. Not verified: I did not build the hold flow on them.
- Explicit graph state (observed): the agent loop is implicit. The runner had to call load/connect/check_rules/verdict by hand. The report, the hold proposal and the routing would need hand-written glue or `pydantic-graph`. pydantic-graph was not tried.
- Our budget (observed): `UsageLimits` is per agent run. It is not our `RunBudget`, which covers steps, LLM calls, cost and wall time across all investigations in a case. The spike does not enforce run-level cost or wall time. `cost_limit` exists in the signature. Not verified.
- Retry and fallback harness: HTTP retries are left to the OpenAI SDK defaults. They are not our traced 1/2/4 s backoff with Retry-After handling. `Faults` injection and the trace JSONL are not wired in, and the spike emits no trace events. Behaviour under timeouts and 5xx errors: not verified. The deterministic fallback is our own code in both versions.
- Friction (observed): the run printed a startup banner to stdout (fixed with `PYDANTIC_AI_NO_BANNER=1`) and two deprecation warnings (a profile key, and `usage` changed from a method to a property).

**Conclusion.** Keep LangGraph as the orchestrator. Checkpoint, interrupt, explicit state, budget and traced harness all work today: 51/51 on the real model. PydanticAI would need extra code or an outside engine to match these, and that part is not verified. The spike did find a real gain: several tool calls per model turn halve the calls on unexplained lines and cut latency about 60%, with the same verdicts on these 3 cases. Next step: get that gain inside the LangGraph `investigate` node. Either let our JSON menu return a list of tool calls, or run PydanticAI inside the node behind `RunBudget` and the fallback. Then re-run the 51-case eval before choosing one.
