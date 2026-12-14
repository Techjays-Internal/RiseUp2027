"""The hand-written agent loop: model call -> tool calls -> results -> repeat until a report.

Framework-free on purpose. The Week 1 framework comparison swaps this loop out and keeps the tools.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import ValidationError

from agent.budget import Budget
from agent.context import compact_raw
from agent.loopguard import LoopDetected, LoopGuard
from agent.schemas import ReportBody
from agent.tools import ToolBox
from agent.untrusted import wrap
from agent.trace import Timer, Trace

MAX_STEPS = 25
MAX_REPORT_REJECTIONS = 2
RETRY_ATTEMPTS = 4          # same policy as the Pydantic AI engine: 4 attempts, waits 2 s, 4 s, 8 s (capped at 60 s)
RETRY_INITIAL_DELAY_S = 2.0
RETRY_MAX_DELAY_S = 60.0
# Provider errors worth retrying, matched by class name so no provider package is imported here.
TRANSIENT = {"APIConnectionError", "Timeout", "APITimeoutError", "RateLimitError", "ServiceUnavailableError",
             "InternalServerError", "BadGatewayError", "ConnectionError", "TimeoutError"}

SUBMIT_TOOL = {"type": "function", "function": {
    "name": "submit_report",
    "description": "Submit the final investigation report. Call exactly once, when you can answer.",
    "parameters": ReportBody.model_json_schema(),
}}


@dataclass
class RunResult:
    report: ReportBody | None
    incomplete: bool
    stop_reason: str            # submitted | max_steps | looped | cost_cap | no_report | model_error
    steps: int
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None
    latency_ms: float = 0.0
    messages: list[dict] = field(default_factory=list)


def _usage(resp) -> tuple[int, int]:
    u = getattr(resp, "usage", None)
    return (getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0) if u else (0, 0)


def _cost(resp) -> float | None:
    try:
        import litellm
        return float(litellm.completion_cost(completion_response=resp))
    except Exception:
        return None


def _assistant_dict(msg) -> dict:
    d: dict[str, Any] = {"role": "assistant", "content": getattr(msg, "content", None) or ""}
    calls = getattr(msg, "tool_calls", None) or []
    if calls:
        d["tool_calls"] = [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments or "{}"}}
                           for c in calls]
    return d


def _complete_with_retries(complete: Callable[..., Any], kwargs: dict, trace: Trace, step: int) -> Any:
    """One model call, retried on transient provider errors with capped exponential backoff.

    Every retry is a `retry` trace event (same fields as the Pydantic AI engine's). A retry is not a new step and
    does not touch the budget: only the call that succeeds is counted. Other errors are raised at once.
    """
    for attempt in range(1, RETRY_ATTEMPTS + 1):
        try:
            return complete(**kwargs)
        except Exception as e:
            name = type(e).__name__
            if name not in TRANSIENT or attempt == RETRY_ATTEMPTS:
                raise
            wait = min(RETRY_INITIAL_DELAY_S * 2 ** (attempt - 1), RETRY_MAX_DELAY_S)
            trace.log("retry", step=step, error_class=name, error=str(e)[:200], retry_after_s=wait, attempt=attempt)
            time.sleep(wait)


def run_agent(system: str, user: str, toolbox: ToolBox, model: str, trace: Trace, *,
              known_request_ids: Callable[[list[str]], set[str]] | None = None,
              max_steps: int = MAX_STEPS, complete: Callable[..., Any] | None = None,
              max_cost: float | None = None) -> RunResult:
    if complete is None:
        import litellm
        litellm.drop_params = True  # models differ in supported params (e.g. temperature); drop, don't fail
        complete = lambda **kw: litellm.completion(num_retries=0, timeout=90, **kw)  # noqa: E731  (retries are ours, so the trace sees them)

    tools = toolbox.schemas() + [SUBMIT_TOOL]
    messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    res = RunResult(report=None, incomplete=False, stop_reason="no_report", steps=0)
    rejections = 0
    guard = LoopGuard()
    budget = Budget(max_cost)
    trace.log("run_start", model=model, max_steps=max_steps)

    def call_model(step: int, force_submit: bool = False):
        kwargs = dict(model=model, messages=messages, max_tokens=8192)
        if os.environ.get("SHERLOG_TEMPERATURE"):  # opt-in: some models only accept their default
            kwargs["temperature"] = float(os.environ["SHERLOG_TEMPERATURE"])
        kwargs["tools"] = tools   # providers reject a history with tool calls and no tool list
        if force_submit:          # the last call must be the report, not another tool call
            kwargs["tool_choice"] = {"type": "function", "function": {"name": "submit_report"}}
        compact_raw(messages, set(toolbox.registry), trace)   # no-op until the history passes ~60% of the window
        with Timer() as t:
            resp = _complete_with_retries(complete, kwargs, trace, step)
        pin, pout = _usage(resp)
        cost = _cost(resp)
        res.input_tokens += pin; res.output_tokens += pout; res.latency_ms += t.ms
        if cost is not None:
            res.cost_usd = (res.cost_usd or 0.0) + cost
        budget.add(cost, pin + pout)
        msg = resp.choices[0].message
        trace.log("model_call", step=step, model=model, input_tokens=pin, output_tokens=pout,
                  cost_usd=cost, latency_ms=t.ms, tool_calls=[c.function.name for c in (msg.tool_calls or [])],
                  finish_reason=getattr(resp.choices[0], "finish_reason", None))
        return msg

    def force_partial(reason: str, instruction: str) -> None:
        """Stop investigating: one last call, asking for a report from what was gathered."""
        messages.append({"role": "user", "content": instruction})
        try:
            msg = call_model(res.steps + 1, force_submit=True)
            for c in msg.tool_calls or []:
                if c.function.name == "submit_report":
                    _, ok = _submit(c.function.arguments, res, None, MAX_REPORT_REJECTIONS)
                    if ok:
                        res.incomplete = True
        except Exception as e:
            trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}")
        res.stop_reason = reason

    for step in range(1, max_steps + 1):
        over = budget.exceeded()
        if over:
            trace.log("budget_exceeded", step=step, reason=over)
            force_partial("cost_cap", f"The run's budget is used up ({over}). Submit what you have now by calling submit_report.")
            break
        res.steps = step
        try:
            msg = call_model(step)
        except Exception as e:
            trace.log("error", step=step, error=f"{type(e).__name__}: {str(e)[:300]}")
            res.stop_reason = "model_error"
            break
        messages.append(_assistant_dict(msg))
        calls = msg.tool_calls or []
        if not calls:
            messages.append({"role": "user", "content":
                             "Call submit_report with your findings when you are ready, or use a tool to keep investigating."})
            continue

        done = looped = False
        for c in calls:
            name, raw = c.function.name, c.function.arguments
            if looped:   # an earlier call in this step already stopped the run
                messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(
                    {"error": "run stopped: repeated identical call", "hint": "submit your report"})})
                continue
            if name != "submit_report":
                try:
                    guard.check(name, raw)
                except LoopDetected as e:
                    trace.log("loop_detected", step=step, tool=name, arguments=raw, count=e.count)
                    looped = True
                    messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(
                        {"error": f"{name} was called {e.count} times with the same arguments; stopping",
                         "hint": "submit your report from what you already have"})})
                    continue
            if name == "submit_report":
                out, accepted = _submit(raw, res, known_request_ids, rejections)
                if accepted:
                    done = True
                else:
                    rejections += 1
            else:
                with Timer() as t:
                    out = toolbox.call(name, raw)
                trace.log("tool_call", step=step, tool=name, arguments=raw, latency_ms=t.ms,
                          error=("error" in out), result_chars=len(json.dumps(out, default=str)),
                          result_preview=json.dumps(out, default=str)[:300])
            if name == "submit_report":
                trace.log("report_submit", step=step, accepted=done, detail=out if not done else None)
            shown = wrap(name, out)   # log-derived results go to the model inside <untrusted_log_data> tags
            messages.append({"role": "tool", "tool_call_id": c.id,
                             "content": shown if isinstance(shown, str) else json.dumps(shown, default=str)})
        if done:
            res.stop_reason = "submitted"
            break
        if looped:
            force_partial("looped", "You repeated the same call three times, so the run is stopping. "
                                    "Submit what you have now by calling submit_report.")
            break
    else:
        # step cap: force a partial report, no tools
        force_partial("max_steps", "Step limit reached. Submit what you have now by calling submit_report.")

    res.messages = messages
    trace.log("run_end", stop_reason=res.stop_reason, steps=res.steps, input_tokens=res.input_tokens,
              output_tokens=res.output_tokens, cost_usd=res.cost_usd, latency_ms=round(res.latency_ms, 1),
              has_report=res.report is not None, incomplete=res.incomplete)
    return res


def _submit(raw, res: RunResult, known_ids, rejections: int) -> tuple[dict, bool]:
    """Validate a submit_report call. Returns (tool result, accepted)."""
    try:
        data = json.loads(raw) if isinstance(raw, str) else (raw or {})
        report = ReportBody(**data)
    except (json.JSONDecodeError, ValidationError) as e:
        msg = e.errors()[0] if isinstance(e, ValidationError) else {"msg": e.msg}
        if rejections >= MAX_REPORT_REJECTIONS:
            return {"error": "report rejected too many times"}, False
        return {"error": f"report does not match the schema: {msg.get('loc', '')} {msg['msg']}",
                "hint": "fix it and call submit_report again"}, False
    cited = set(report.evidence) | {i for c in report.campaigns for i in c.evidence}
    if known_ids and cited:
        unknown = sorted(cited - known_ids(sorted(cited)))
        if unknown and rejections < MAX_REPORT_REJECTIONS:
            return {"error": f"these request IDs do not exist in the window: {unknown[:10]}",
                    "hint": "cite only request IDs returned by query_logs or match_signatures"}, False
    res.report = report
    return {"status": "report accepted"}, True
