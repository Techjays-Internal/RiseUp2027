"""Pydantic AI version of the Sherlog loop. Wraps the existing ToolBox; ReportBody is the typed output."""
from __future__ import annotations

import json, os, time
from decimal import Decimal

from pydantic_ai import Agent, ModelRetry, Tool
from pydantic_ai.capabilities import Hooks
from pydantic_ai.exceptions import UnexpectedModelBehavior, UsageLimitExceeded
from pydantic_ai.usage import UsageLimits

from agent.engine import DEFAULT_MODEL
from agent.loop import MAX_REPORT_REJECTIONS, MAX_STEPS, RunResult
from agent.prompts import SYSTEM_PROMPT, USER_TEMPLATE
from agent.schemas import InvestigationReport, Period, ReportBody, Verdict
from agent.tools import ToolBox, _clean
from agent.trace import Trace


def resolve_model(s: str):
    """LiteLLM-style 'provider/model' -> Pydantic AI native 'provider:model'. 'litellm/x/y' -> LiteLLM proxy."""
    if s.startswith("litellm/"):
        from pydantic_ai.models.openai import OpenAIChatModel
        from pydantic_ai.providers.litellm import LiteLLMProvider  # talks to a LiteLLM *proxy* (api_base)
        return OpenAIChatModel(s[len("litellm/"):], provider=LiteLLMProvider(api_base=os.environ.get("LITELLM_API_BASE")))
    return s.replace("/", ":", 1) if "/" in s else s


def make_tools(tb: ToolBox) -> list[Tool]:
    # Reuse our Args models verbatim: same description + JSON schema as ToolBox.schemas(); ToolBox.call
    # still validates args and returns {"error","hint"} dicts, so no tool logic is reimplemented.
    return [Tool.from_schema(function=(lambda _n=name, **kw: tb.call(_n, kw)), name=name, description=desc,
                             json_schema=_clean(model.model_json_schema()))
            for name, (desc, model, _fn) in tb.registry.items()]


def make_trace_hooks(trace: Trace, state: dict) -> Hooks:
    h = Hooks()

    @h.on.model_request
    async def _model(ctx, *, request_context, handler):
        t0 = time.perf_counter()
        resp = await handler(request_context)
        ms = round((time.perf_counter() - t0) * 1000, 1)
        state["steps"] += 1; state["latency_ms"] += ms
        u = resp.usage
        trace.log("model_call", step=state["steps"], model=state["model"], input_tokens=u.input_tokens,
                  output_tokens=u.output_tokens, cost_usd=_cost(resp), latency_ms=ms,
                  tool_calls=[p.tool_name for p in resp.tool_calls], finish_reason=resp.finish_reason)
        return resp

    @h.on.tool_execute
    async def _tool(ctx, *, call, tool_def, args, handler):
        t0 = time.perf_counter()
        out = await handler(args)
        s = json.dumps(out, default=str)
        trace.log("tool_call", step=state["steps"], tool=call.tool_name, arguments=call.args_as_json_str(),
                  latency_ms=round((time.perf_counter() - t0) * 1000, 1), error=isinstance(out, dict) and "error" in out,
                  result_chars=len(s), result_preview=s[:300])
        return out
    return h


def _cost(resp) -> float | None:
    try:
        return float(resp.cost().total_price)   # genai-prices lookup, no LiteLLM needed
    except Exception:
        return None


def investigate(period: Period, store, *, model=None, trace: Trace | None = None, max_steps: int = MAX_STEPS,
                cost_limit_usd: float | None = None):
    model = model or os.environ.get("SHERLOG_MODEL", DEFAULT_MODEL)
    trace, tb = trace or Trace(), ToolBox(store, period.start, period.end)
    state = {"steps": 0, "latency_ms": 0.0, "model": model if isinstance(model, str) else getattr(model, "model_name", "?"),
             "rejections": 0}

    agent = Agent(resolve_model(model) if isinstance(model, str) else model, output_type=ReportBody,
                  instructions=SYSTEM_PROMPT, tools=make_tools(tb), retries={'output': MAX_REPORT_REJECTIONS, 'tools': 1},
                  capabilities=[make_trace_hooks(trace, state)])

    @agent.output_validator
    def _grounded(report: ReportBody) -> ReportBody:
        cited = set(report.evidence) | {i for c in report.campaigns for i in c.evidence}
        if cited:
            ph = ",".join("?" * len(cited))
            real = {r[0] for r in store.rows(f"SELECT request_id FROM requests WHERE request_id IN ({ph})", sorted(cited))}
            if cited - real:
                state["rejections"] += 1
                raise ModelRetry(f"these request IDs do not exist in the window: {sorted(cited - real)[:10]}. "
                                 "Cite only request IDs returned by query_logs or match_signatures.")
        return report

    trace.log("run_start", model=state["model"], max_steps=max_steps)
    res = RunResult(report=None, incomplete=False, stop_reason="no_report", steps=0)
    limits = UsageLimits(request_limit=max_steps, cost_limit=Decimal(str(cost_limit_usd)) if cost_limit_usd else None)
    try:
        run = agent.run_sync(USER_TEMPLATE.format(start=period.start.isoformat(), end=period.end.isoformat()),
                             usage_limits=limits, model_settings={"temperature": 0, "max_tokens": 4096})
        res.report, res.stop_reason = run.output, "submitted"
        u = run.usage; res.input_tokens, res.output_tokens = u.input_tokens, u.output_tokens
    except UsageLimitExceeded as e:
        trace.log("error", error=f"UsageLimitExceeded: {e}"); res.stop_reason = "max_steps"
    except UnexpectedModelBehavior as e:   # output retries exhausted
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}"); res.stop_reason = "no_report"
    except Exception as e:
        trace.log("error", error=f"{type(e).__name__}: {str(e)[:300]}"); res.stop_reason = "model_error"
    res.steps, res.latency_ms = state["steps"], state["latency_ms"]
    trace.log("run_end", stop_reason=res.stop_reason, steps=res.steps, input_tokens=res.input_tokens,
              output_tokens=res.output_tokens, cost_usd=None, latency_ms=round(res.latency_ms, 1),
              has_report=res.report is not None, incomplete=res.incomplete)
    body = res.report or ReportBody(verdict=Verdict.unclear,
                                    summary=f"Investigation did not produce a report (stopped: {res.stop_reason}).")
    return InvestigationReport(**body.model_dump(), period=period, incomplete=res.report is None), res, trace
