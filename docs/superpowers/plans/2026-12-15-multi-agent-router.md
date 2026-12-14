# Multi-agent router experiment Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A router + specialists agent, selectable as `--loop multi`, measured against the single LangGraph agent on the same eval cases for quality, cost and latency.

**Architecture:** A Python orchestrator, not a parent LangGraph graph: one router model call picks an ordered list of specialists; each specialist is the existing `create_agent` setup (same middleware) with its own tool subset and prompt, run on its own checkpointer thread, sharing one tracer, one step counter and one guard for the whole run. Pause and resume reuse the existing interrupt path per specialist thread, so no subgraph interrupt handling is needed (this replaces the spec's "parent StateGraph with subgraph nodes"; behaviour, `RunResult` and grading are as the spec says). Later specialists get the earlier ones' messages as history.

**Tech Stack:** Python, LangChain `create_agent`, LangGraph `InMemorySaver`/`interrupt`, pytest with `tests/fakes_lc.py:ScriptedChatModel`, SubAPI for live runs.

**Spec:** `docs/superpowers/specs/2026-12-15-multi-agent-router-design.md`

## Global Constraints

- The default loop (`langgraph`) must behave exactly as today: `SYSTEM_PROMPT` byte-identical, all existing tests pass unchanged except where a task says otherwise.
- Same `MODEL` from `.env` for router and specialists; same policy text; graders, judge and rubric unchanged.
- Specialists: `refunds` (check_refund_eligibility, check_replacement_eligibility, issue_refund, create_replacement; policy sections "Refunds", "Damaged or wrong items"), `cancellations` (cancel_order; "Cancellations"), `orders` (no own tools; "Missing parcels"). Shared by all: get_order, get_customer, list_orders, search_policy, escalate_to_human, send_reply. "Privacy" and the security paragraph go to every specialist.
- Route: 1 to 3 names, deduplicated, order kept. Router failure (exception, no `route` call, empty list, unknown name) falls back to the single-agent prompt and all tools, specialist name `fallback`, with a `router_fallback` trace event.
- Only the last specialist has `send_reply`; earlier ones end with a plain-text note.
- The router call counts as a model call (step) for the step cap and for graders.
- Not in the web app or the `resume` CLI.
- No em-dash character anywhere (code, comments, docs, commit messages).
- Every commit needs the user's go-ahead first (one approval per commit).

## Review Focus

- A specialist pauses for review and the decision is "deny": the specialists after it must still run and the last one must still reply.
- Two gated calls in one specialist batch: both become pending, and resume answers both.
- A non-last specialist tries to call `send_reply` anyway: it gets a tool error back, nothing is sent, the run continues.
- The step cap or cost cap is hit in the second specialist: the run stops with `max_steps`/`cost_cap` like the single agent, with no later specialist run.
- The router repeats a name or names four specialists: deduplicated and capped at 3, no fallback.

---

### Task 1: Prompt pieces as named rules; router and specialist prompts

**Files:**
- Modify: `support_resolver/agent/prompt.py`
- Create: `support_resolver/agent/prompt_multi.py`
- Modify: `support_resolver/policy/__init__.py` (add `policy_section`)
- Test: `tests/test_prompt_multi.py`

**Interfaces:**
- Produces: `policy_section(title: str) -> str` (the `## title` section of policy.md, heading included; `KeyError` if absent). In `prompt.py`, the existing bullets as module constants (names below), and `SYSTEM_PROMPT` assembled from them, byte-identical. In `prompt_multi.py`: `ROUTER_PROMPT: str`, `SPECIALIST_NAMES = ("refunds", "cancellations", "orders")`, `specialist_prompt(name: str, final: bool) -> str`, `handoff_message(name: str) -> str`.

- [ ] **Step 1: Record the current prompt's hash.** Run `uv run python -c "import hashlib;from support_resolver.agent.prompt import SYSTEM_PROMPT as s;print(hashlib.sha256(s.encode()).hexdigest())"` and paste the value into the test below.

- [ ] **Step 2: Write the failing tests** in `tests/test_prompt_multi.py`:

```python
def test_system_prompt_unchanged():
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == "<value from step 1>"

def test_policy_section():
    assert policy_section("Cancellations").startswith("## Cancellations")
    assert "## Refunds" not in policy_section("Cancellations")

@pytest.mark.parametrize("name,has,lacks", [
    ("refunds", ["## Refunds", "## Damaged or wrong items", RULE_APPROVAL], ["## Cancellations", RULE_CANCEL]),
    ("cancellations", ["## Cancellations", RULE_CANCEL], ["## Damaged or wrong items", RULE_DAMAGED]),
    ("orders", ["## Missing parcels", RULE_OVERDUE], ["## Refunds", RULE_CANCEL]),
])
def test_specialist_prompt_sections(name, has, lacks):
    p = specialist_prompt(name, final=True)
    assert all(h in p for h in has) and not any(x in p for x in lacks)
    assert "## Privacy" in p and SECURITY in p and RULE_REPLY_ONCE in p

def test_non_final_specialist_does_not_reply():
    p = specialist_prompt("cancellations", final=False)
    assert RULE_REPLY_ONCE not in p and "another colleague will reply" in p

def test_router_prompt_names_every_specialist():
    assert all(n in ROUTER_PROMPT for n in SPECIALIST_NAMES) and SECURITY in ROUTER_PROMPT
    assert "## Refunds" not in ROUTER_PROMPT
```

- [ ] **Step 3: Run to see them fail.** `uv run pytest tests/test_prompt_multi.py -v`, expected: ImportError.

- [ ] **Step 4: Implement.** In `prompt.py` split the "How to work" bullets into constants, each holding one bullet line exactly as today: `RULE_FACTS`, `RULE_NOT_FOUND`, `RULE_LIST_ORDERS`, `RULE_DAMAGED`, `RULE_CANCEL`, `RULE_OVERDUE`, `RULE_POLICY_Q`, `RULE_CHECK_FIRST`, `RULE_APPROVAL`, `RULE_DECLINED`, `RULE_REPLY_ONCE`, `RULE_SHORT`, plus `SECURITY` (the security paragraph); `SYSTEM_PROMPT` joins them in today's order. Specialist rule sets: all get FACTS, NOT_FOUND, LIST_ORDERS, POLICY_Q, CHECK_FIRST, SHORT; refunds adds DAMAGED, APPROVAL, DECLINED; cancellations adds CANCEL, APPROVAL; orders adds OVERDUE. `final=True` adds REPLY_ONCE; `final=False` instead says: "Do not reply to the customer: another colleague will reply. When your part is done, end with a short plain-text note of what you did and found." The router prompt lists each specialist with one line on what it handles, says to call `route` once with the specialists in the order the ticket needs them (1 to 3), and includes `SECURITY`. `handoff_message(name)` is the user-turn text given to a later specialist: "A colleague handled the part above. Now do your part of the ticket as the <name> specialist."

- [ ] **Step 5: Run tests.** `uv run pytest -q`, expected: all pass (the existing prompt tests included).

- [ ] **Step 6: Ask the user, then commit** `refactor: prompt rules as named pieces; router and specialist prompts`.

### Task 2: Reusable agent pieces in `agent_langgraph.py`

**Files:**
- Modify: `support_resolver/agent/agent_langgraph.py`
- Modify: `support_resolver/agent/loop_raw.py` (two new `RunResult` fields)
- Test: `tests/test_agent_langgraph.py`

**Interfaces:**
- Produces:
  - `TraceCallbacks.agent: str | None = None`; when set, every `model_call` event gets `agent=<value>`.
  - `build_agent(model, tools: list[StructuredTool], system_prompt: str, checkpointer, callbacks: TraceCallbacks, guard) -> CompiledGraph` (same middleware list as today, `guard` passed in).
  - `invoke_until_stop(agent, first_input, ctx, settings, callbacks, guard_state, config, checkpointer, *, expect_reply: bool = True) -> tuple[str | None, str | None, list]` returning `(stop_reason or None if it should continue, error, interrupts)`; with `expect_reply=False` there is no nudge and a run that ends without a reply returns `None`.
  - `finish_segment(ctx, tracer, callbacks, stop_reason, error, interrupts, config) -> RunResult` (pause recording, supersede leftovers, run_end; today's tail of `_segment`).
  - `_segment` becomes `invoke_until_stop` plus `finish_segment`; `_agent` uses `build_agent`.
  - `RunResult.route: list[str] | None = None`, `RunResult.paused_agent: str | None = None`.

- [ ] **Step 1: Write the failing test** `test_model_call_event_carries_agent_label`: build `TraceCallbacks`, set `.agent = "refunds"`, run one scripted call through `build_agent` with a reply, assert the trace's `model_call` events have `"agent": "refunds"`; and a second run with `.agent = None` has no `agent` key.
- [ ] **Step 2: Run it to see it fail.** `uv run pytest tests/test_agent_langgraph.py -k agent_label -v`.
- [ ] **Step 3: Implement the extraction** as in Interfaces, with no behaviour change.
- [ ] **Step 4: Run all tests.** `uv run pytest -q`, expected: every existing test passes unchanged, plus the new one.
- [ ] **Step 5: Ask the user, then commit** `refactor: reusable agent building blocks for a multi-agent loop`.

### Task 3: The router + specialists agent

**Files:**
- Create: `support_resolver/agent/agent_multi.py`
- Test: `tests/test_agent_multi.py`

**Interfaces:**
- Consumes: Task 1 prompts; Task 2 `build_agent`, `invoke_until_stop`, `finish_segment`, `TraceCallbacks`, `_guard`, `lc_tools`.
- Produces:
  - `SPECIALIST_TOOLS: dict[str, tuple[str, ...]]` (spec's table; `fallback` = every tool).
  - `parse_route(tool_calls: list[dict]) -> tuple[list[str] | None, str]`: the names from the first `route` call, deduplicated in order, capped at 3; `(None, reason)` on no call, empty list or an unknown name.
  - `run_ticket_multi(ticket, ctx, settings, tracer, model=None, *, checkpointer=None, thread_id=None) -> RunResult`
  - `resume_multi(thread_id, pending, decisions, ctx, settings, tracer, model=None, *, checkpointer, resumed_from, ticket=None, previous: RunResult) -> RunResult`
- Behaviour: the router is one call of `model.bind_tools([route])` (tool `route`, args `specialists: list[enum]`, `reason: str`), wrapped in `call_with_retries` with `settings` retries and traced with `callbacks.agent = "router"`; trace event `route` with names and reason, or `router_fallback` with the reason. Specialist `i` runs on thread `f"{thread_id}:{name}"`, `final = (i == last)`, tools `SPECIALIST_TOOLS[name]` minus `send_reply` when not final, input = previous specialist's final message history (system prompt excluded) plus `HumanMessage(handoff_message(name))`, or the ticket for the first. A pause returns `finish_segment(...)` with `route` and `paused_agent` set. `resume_multi` resumes `previous.paused_agent`'s thread with `resume_command`, then runs the rest of `previous.route`. `RunResult.route` is set on every result (`["fallback"]` after a fallback).

- [ ] **Step 1: Write the failing tests** (ScriptedChatModel; the existing `env` fixture pattern from `tests/test_agent_langgraph.py`):
  - `test_parse_route`: `[("route", {"specialists": ["refunds"]})]` gives `["refunds"]`; `["refunds", "refunds", "orders", "cancellations", "orders"]` gives `["refunds", "orders", "cancellations"]`; no call, `[]` and `["billing"]` give `None`.
  - `test_single_specialist_refund`: router routes `refunds`; specialist does get_order, check, issue_refund, send_reply; outcome `refunded`, stop `final`, `route == ["refunds"]`, the trace has one `route` event and `model_call` agents `["router", "refunds", ...]`.
  - `test_two_specialists_share_history_and_last_replies`: route `["cancellations", "refunds"]`; the first specialist's tools exclude `send_reply`, it ends with text; the second's first model input contains the first's ToolMessage for `get_order`; exactly one reply action.
  - `test_router_fallback_on_bad_route`: router returns plain text; run uses all tools and the full prompt, `route == ["fallback"]`, a `router_fallback` event with a reason.
  - `test_router_exception_falls_back`: router raises a non-transient error, same as above.
  - `test_router_counts_as_a_step`: `max_steps=2`, router plus one specialist lookup, run stops `max_steps`.
  - `test_pause_in_first_specialist_then_deny_runs_the_rest` (Review Focus 1): route `["refunds", "orders"]`, refund over $50 pauses (`stop_reason == "paused"`, `paused_agent == "refunds"`); `resume_multi` with deny finishes `refunds`, runs `orders`, which replies; stop `final`.
  - `test_two_gated_calls_in_one_batch` (Review Focus 2): both pending; resume with both decisions answers both.
  - `test_non_final_send_reply_is_refused` (Review Focus 3): a non-final specialist emitting `send_reply` gets a tool error, no reply action, run continues.
  - `test_cost_cap_in_second_specialist_stops_run` (Review Focus 4): stop `cost_cap`, no third specialist call.
- [ ] **Step 2: Run them to see them fail.** `uv run pytest tests/test_agent_multi.py -v`.
- [ ] **Step 3: Implement `agent_multi.py`** per Interfaces.
- [ ] **Step 4: Run all tests.** `uv run pytest -q`, all pass.
- [ ] **Step 5: Ask the user, then commit** `feat: router + specialists agent (experiment)`.

### Task 4: Wiring into sessions, the CLI and the eval runner

**Files:**
- Modify: `support_resolver/session.py`, `support_resolver/cli.py`, `support_resolver/evals/run_evals.py`
- Create: `evals/routes.json`
- Test: `tests/test_session.py`, `tests/test_cli.py`, `tests/test_run_evals.py`, `tests/test_cases.py`

**Interfaces:**
- Consumes: Task 3 `run_ticket_multi`, `resume_multi`.
- Produces: `AGENTS["multi"]`; `session.PAUSING: dict[str, tuple[run_fn, resume_fn]]` for `langgraph` and `multi`; `_run_langgraph` generalised to `_run_pausing(name, ...)` passing `previous=result` to resume (`resume_langgraph` accepts and ignores `previous`). `CaseResult.route: list[str] | None`, `CaseResult.router_fallback: bool`. Summary fields only when `loop == "multi"`: `cost_by_agent` (`{agent: {"model_calls", "cost_usd"}}` from traces), `router_fallbacks` (int), `pass_rate_fallback_as_fail` (float), `router_accuracy` (`{"correct", "total", "with_extra"}`). `evals/routes.json`: `{case_id: [needed specialists]}` for all 54 cases.

- [ ] **Step 1: Write `evals/routes.json`** by hand from each case's ticket and expected outcome (needed specialists only, in ticket order), before any multi-agent run. Test `test_routes_cover_every_case`: keys equal the set of case ids in `evals/cases/`, every value is a non-empty list of names in `SPECIALIST_NAMES`.
- [ ] **Step 2: Write the failing wiring tests:** `test_run_case_multi_pauses_and_resumes` (session, scripted model, decision `approve`: two segments, merged outcome `refunded`); `test_cli_multi_without_decision_exits` (CLI `--loop multi` with no `--approve/--deny` exits non-zero with a message saying the multi loop needs a decision for gated actions); `test_run_evals_multi_summary_fields` (two fake cases, one with a fallback: `router_fallbacks == 1`, `pass_rate_fallback_as_fail == 0.5` when both pass, `router_accuracy["total"] == 2`, `cost_by_agent` has `router`); `test_other_loops_summary_has_no_multi_fields`.
- [ ] **Step 3: Run them to see them fail.**
- [ ] **Step 4: Implement** per Interfaces; `--loop` choices come from `AGENTS`; the CLI passes `make_model()` for both pausing loops. Router accuracy: correct when `set(needed) <= set(route)`; `with_extra` counts correct routes with more names than needed; fallback runs count as incorrect.
- [ ] **Step 5: Run all tests.** `uv run pytest -q`, all pass.
- [ ] **Step 6: Ask the user, then commit** `feat: --loop multi in the CLI and run-evals, with routes and cost by agent`.

### Task 5: Live smoke run and defect fixes (live)

- [ ] **Step 1:** `uv run run-evals --loop multi` (dev, once, about $2.50). Read every failing trace.
- [ ] **Step 2:** Fix only defects (crashes, broken pause/resume, a prompt piece missing from a specialist that the single prompt has); no quality tuning. Each fix gets a test, and each commit needs the user's go-ahead. Record what was found in `DECISIONS.md`.

### Task 6: Measured runs (live)

- [ ] **Step 1:** `uv run run-evals --repeat 3` (single, dev). Copy the summary to `evals/results/<run_id>-dev-single-compare-summary.json`.
- [ ] **Step 2:** Straight after, `uv run run-evals --loop multi --repeat 3 --baseline evals/results/<step 1 file>`. Copy to `evals/results/<run_id>-dev-multi-summary.json`. Report the verdict as it comes out.
- [ ] **Step 3:** `uv run run-evals --loop multi --split held_out` once. Copy to `evals/results/<run_id>-held-out-multi-summary.json`.

### Task 7: Write-up and ship

- [ ] **Step 1:** `EVALS.md` section "Single vs multi-agent": the table (overall and per dimension, agent cost, seconds and model calls per case), cost by agent, router accuracy and fallbacks, the score with fallbacks counted as failures, failures only the multi variant shows, held-out, and what it means. `DECISIONS.md` entry. README: `--loop multi` in the commands list. `CLAUDE.md`: one line in the architecture section.
- [ ] **Step 2:** Fresh clone of the branch: `uv sync`, `uv run pytest`, `uv run run-evals --loop multi --only refund-in-window`.
- [ ] **Step 3:** Ask the user; commit; push; PR into `dev`. If the numbers are not in by Wednesday 2026-12-17, stop here and ship the reflection only (spec decision).
