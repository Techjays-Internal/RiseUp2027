"""Pydantic AI engine: the framework version of the Sherlog loop (chosen Week 1, see DECISIONS.md).

Same tools (ToolBox), same typed output (ReportBody), same Trace events and RunResult as the raw loop
in agent/loop.py, so graders and reports do not care which engine ran.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any

from pydantic_ai import Agent, ModelRetry, RunContext, Tool
from pydantic_ai.capabilities import Hooks, ProcessHistory, RetryOnModelErrors
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.usage import UsageLimits

from agent.budget import Budget, BudgetExceeded
from agent.context import make_pai_processor
from agent.loopguard import LoopDetected, LoopGuard
from agent.loop import MAX_REPORT_REJECTIONS, MAX_STEPS, RunResult
from agent.prompts import SYSTEM_PROMPT as _RAW_PROMPT, USER_TEMPLATE

# The raw loop's terminal tool is `submit_report`; Pydantic AI names its output tool `final_result`.
# Tell the model the name it will actually see (a live demo run said "no submit_report tool was available").
SYSTEM_PROMPT = _RAW_PROMPT.replace("submit_report", "final_result")
from agent.schemas import ReportBody
from agent.store import LogStore
from agent.tools import ToolBox, _clean
from agent.trace import Trace
from agent.untrusted import wrap


def resolve_model(model: Any) -> Any:
    """LiteLLM-style 'provider/model' -> Pydantic AI 'provider:model'. Model objects pass through."""
    if isinstance(model, str) and "/" in model:
        return model.replace("/", ":", 1)
    return model


MODEL_TIMEOUT_S = 60.0
# Transient model errors (rate limit 429, overloaded, 5xx, dropped connection, timeout) are retried by the
# framework's RetryOnModelErrors: honours Retry-After, jittered exponential wait, same step (no extra budget).
RETRY_ATTEMPTS = 4
RETRY_INITIAL_DELAY_S = 2.0
RETRY_MAX_DELAY_S = 60.0


def _settings() -> dict:
    s: dict[str, Any] = {"max_tokens": 4096, "timeout": MODEL_TIMEOUT_S}
    if os.environ.get("SHERLOG_TEMPERATURE"):  # opt-in: some models only accept their default
        s["temperature"] = float(os.environ["SHERLOG_TEMPERATURE"])
    return s


def make_tools(tb: ToolBox) -> list[Tool]:
    """Reuse our Args models verbatim; ToolBox.call still validates and returns {'error','hint'} dicts."""
    return [Tool.from_schema(function=(lambda _n=name, **kw: tb.call(_n, kw)), name=name, description=desc,
                             json_schema=_clean(model.model_json_schema()))
            for name, (desc, model, _fn) in tb.registry.items()]


def _cost(resp) -> float | None:
    try:
        return float(resp.cost().total_price)
    except Exception:
        return None


def _hooks(trace: Trace, state: dict, budget: Budget) -> Hooks:
    h = Hooks()
    guard = LoopGuard()

    @h.on.model_request
    async def _model(ctx, *, request_context, handler):
        over = budget.exceeded()
        if over:   # checked before the call: the run overshoots by at most one request
            trace.log("budget_exceeded", step=state["steps"] + 1, reason=over)
            raise BudgetExceeded(over)
        t0 = time.perf_counter()
        resp = await handler(request_context)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        state["steps"] += 1
        for a in getattr(resp, "failed_attempts", None) or []:  # one `retry` event per retried attempt
            trace.log("retry", step=state["steps"], error_class=(a.error or "").split(":")[0], error=(a.error or "")[:200],
                      retry_after_s=a.retry_after, attempt_ms=round(a.duration.total_seconds() * 1000, 1))
        state["latency_ms"] += ms
        cost = _cost(resp)
        if cost is not None:
            state["cost"] = (state["cost"] or 0.0) + cost
        u = resp.usage
        budget.add(cost, (u.input_tokens or 0) + (u.output_tokens or 0))
        trace.log("model_call", step=state["steps"], model=state["model"], input_tokens=u.input_tokens,
                  output_tokens=u.output_tokens, cost_usd=cost, latency_ms=ms,
                  tool_calls=[p.tool_name for p in resp.tool_calls], finish_reason=resp.finish_reason)
        return resp

    @h.on.tool_execute
    async def _tool(ctx, *, call, tool_def, args, handler):
        try:
            guard.check(call.tool_name, call.args_as_json_str())
        except LoopDetected as e:   # the third identical call is not executed; the engine ends the run
            trace.log("loop_detected", step=state["steps"], tool=call.tool_name,
                      arguments=call.args_as_json_str(), count=e.count)
            raise
        t0 = time.perf_counter()
        out = await handler(args)
        s = json.dumps(out, default=str)
        trace.log("tool_call", step=state["steps"], tool=call.tool_name, arguments=call.args_as_json_str(),
                  latency_ms=round((time.perf_counter() - t0) * 1000, 1),
                  error=isinstance(out, dict) and "error" in out, result_chars=len(s), result_preview=s[:300])
        state["tool_log"].append((call.tool_name, call.args_as_json_str(), s[:600]))
        return wrap(call.tool_name, out)

    return h


def _partial_report(model: Any, state: dict, user: str) -> ReportBody | None:
    """Step cap hit: one tool-less call asking for a report from what the tools already returned."""
    notes = "\n".join(f"- {n}({a[:160]}) -> {r}" for n, a, r in state["tool_log"][-12:]) or "(no tool results)"
    try:
        agent = Agent(model, output_type=ReportBody, instructions=SYSTEM_PROMPT, retries={"output": 1})
        out = agent.run_sync(
            f"{user}\n\nThe step limit was reached. Results gathered so far:\n{notes}\n\n"
            "Submit the best report you can from this. Cite only request IDs that appear above.",
            model_settings=_settings())
        return out.output
    except Exception:
        return None


def run_pydantic_ai(period, store: LogStore, model: Any, trace: Trace, *, max_steps: int = MAX_STEPS,
                    known_ids=None, max_cost: float | None = None, user: str | None = None) -> RunResult:
    tb = ToolBox(store, period.start, period.end)
    model = resolve_model(model)
    state = {"steps": 0, "latency_ms": 0.0, "cost": None, "tool_log": [],
             "model": model if isinstance(model, str) else getattr(model, "model_name", "?")}
    res = RunResult(report=None, incomplete=False, stop_reason="no_report", steps=0)
    trace.log("run_start", model=state["model"], max_steps=max_steps, engine="pydantic_ai")
    try:  # Pydantic AI resolves the provider here: a missing key or unknown model raises at construction
        agent = Agent(model, output_type=ReportBody, instructions=SYSTEM_PROMPT, tools=make_tools(tb),
                      retries={"output": MAX_REPORT_REJECTIONS, "tools": 1}, capabilities=[
                          RetryOnModelErrors(max_attempts=RETRY_ATTEMPTS, initial_delay=RETRY_INITIAL_DELAY_S,
                                             max_delay=RETRY_MAX_DELAY_S),
                          ProcessHistory(make_pai_processor(set(tb.registry), trace)),
                          _hooks(trace, state, Budget(max_cost))])
    except Exception as e:
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}")
        res.stop_reason = "model_error"
        trace.log("run_end", stop_reason=res.stop_reason, steps=0, input_tokens=0, output_tokens=0, cost_usd=None,
                  latency_ms=0.0, has_report=False, incomplete=False)
        return res

    @agent.output_validator
    def _grounded(ctx: RunContext, report: ReportBody) -> ReportBody:
        cited = set(report.evidence) | {i for c in report.campaigns for i in c.evidence}
        if not cited:
            return report
        ph = ",".join("?" * len(cited))
        real = {r[0] for r in store.rows(f"SELECT request_id FROM requests WHERE request_id IN ({ph})", sorted(cited))}
        missing = sorted(cited - real)
        # reject up to MAX_REPORT_REJECTIONS times; after that accept so the grader can fail the case
        if missing and ctx.retry < MAX_REPORT_REJECTIONS:
            trace.log("report_rejected", step=state["steps"], reason="unknown_evidence_ids", missing=missing[:10])
            raise ModelRetry(f"these request IDs do not exist in the window: {missing[:10]}. "
                             "Cite only request IDs returned by query_logs or match_signatures.")
        return report

    user = user or USER_TEMPLATE.format(start=period.start.isoformat(), end=period.end.isoformat())
    try:
        run = agent.run_sync(user, usage_limits=UsageLimits(request_limit=max_steps), model_settings=_settings())
        res.report, res.stop_reason = run.output, "submitted"
        res.input_tokens, res.output_tokens = run.usage.input_tokens, run.usage.output_tokens
    except LoopDetected as e:
        trace.log("error", error=f"LoopDetected: {e}")
        res.stop_reason = "looped"
        res.report = _partial_report(model, state, user)
        res.incomplete = res.report is not None
    except BudgetExceeded as e:
        trace.log("error", error=f"BudgetExceeded: {e.reason}")
        res.stop_reason = "cost_cap"
        res.report = _partial_report(model, state, user)
        res.incomplete = res.report is not None
    except UsageLimitExceeded as e:
        trace.log("error", error=f"UsageLimitExceeded: {str(e)[:200]}")
        res.stop_reason = "max_steps"
        res.report = _partial_report(model, state, user)
        res.incomplete = res.report is not None
    except UnexpectedModelBehavior as e:  # output retries exhausted on a schema failure
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}")
        res.stop_reason = "no_report"
    except Exception as e:
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}")
        res.stop_reason = "model_error"
    res.steps, res.latency_ms, res.cost_usd = state["steps"], state["latency_ms"], state["cost"]
    if res.input_tokens == 0 and res.output_tokens == 0:  # run failed before usage was returned: sum the trace
        mc = [e for e in trace.events if e["type"] == "model_call"]
        res.input_tokens = sum(e["input_tokens"] or 0 for e in mc)
        res.output_tokens = sum(e["output_tokens"] or 0 for e in mc)
    trace.log("run_end", stop_reason=res.stop_reason, steps=res.steps, input_tokens=res.input_tokens,
              output_tokens=res.output_tokens, cost_usd=res.cost_usd, latency_ms=round(res.latency_ms, 1),
              has_report=res.report is not None, incomplete=res.incomplete)
    return res
