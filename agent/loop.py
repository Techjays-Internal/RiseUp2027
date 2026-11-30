"""The hand-written agent loop: model call -> tool calls -> results -> repeat until a report.

Framework-free on purpose. The Week 1 framework comparison swaps this loop out and keeps the tools.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Callable

from pydantic import ValidationError

from agent.schemas import ReportBody
from agent.tools import ToolBox
from agent.trace import Timer, Trace

MAX_STEPS = 20
MAX_REPORT_REJECTIONS = 2

SUBMIT_TOOL = {"type": "function", "function": {
    "name": "submit_report",
    "description": "Submit the final investigation report. Call exactly once, when you can answer.",
    "parameters": ReportBody.model_json_schema(),
}}


@dataclass
class RunResult:
    report: ReportBody | None
    incomplete: bool
    stop_reason: str            # submitted | max_steps | no_report | model_error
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


def run_agent(system: str, user: str, toolbox: ToolBox, model: str, trace: Trace, *,
              known_request_ids: Callable[[list[str]], set[str]] | None = None,
              max_steps: int = MAX_STEPS, complete: Callable[..., Any] | None = None) -> RunResult:
    if complete is None:
        import litellm
        litellm.drop_params = True  # models differ in supported params (e.g. temperature); drop, don't fail
        complete = lambda **kw: litellm.completion(num_retries=2, timeout=90, **kw)  # noqa: E731

    tools = toolbox.schemas() + [SUBMIT_TOOL]
    messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    res = RunResult(report=None, incomplete=False, stop_reason="no_report", steps=0)
    rejections = 0
    trace.log("run_start", model=model, max_steps=max_steps)

    def call_model(step: int, allow_tools: bool = True):
        kwargs = dict(model=model, messages=messages, max_tokens=4096)
        if os.environ.get("SHERLOG_TEMPERATURE"):  # opt-in: some models only accept their default
            kwargs["temperature"] = float(os.environ["SHERLOG_TEMPERATURE"])
        if allow_tools:
            kwargs["tools"] = tools
        with Timer() as t:
            resp = complete(**kwargs)
        pin, pout = _usage(resp)
        cost = _cost(resp)
        res.input_tokens += pin; res.output_tokens += pout; res.latency_ms += t.ms
        if cost is not None:
            res.cost_usd = (res.cost_usd or 0.0) + cost
        msg = resp.choices[0].message
        trace.log("model_call", step=step, model=model, input_tokens=pin, output_tokens=pout,
                  cost_usd=cost, latency_ms=t.ms, tool_calls=[c.function.name for c in (msg.tool_calls or [])],
                  finish_reason=getattr(resp.choices[0], "finish_reason", None))
        return msg

    for step in range(1, max_steps + 1):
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

        done = False
        for c in calls:
            name, raw = c.function.name, c.function.arguments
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
            messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(out, default=str)})
        if done:
            res.stop_reason = "submitted"
            break
    else:
        # step cap: force a partial report, no tools
        messages.append({"role": "user", "content":
                         "Step limit reached. Submit what you have now by calling submit_report."})
        try:
            msg = call_model(max_steps + 1)
            for c in msg.tool_calls or []:
                if c.function.name == "submit_report":
                    _, ok = _submit(c.function.arguments, res, None, MAX_REPORT_REJECTIONS)
                    if ok:
                        res.incomplete = True
        except Exception as e:
            trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}")
        res.stop_reason = "max_steps"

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
