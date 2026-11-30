"""Pydantic AI version of the triage agent (Week 1 spike).

Same tools, same Trace events and same run() interface as agent_raw. The framework owns the
loop; submit_report is a ToolOutput, so the final report stays a tool call (SubAPI can't mix
tools with response_format) and is validated as a pydantic model before the run ends.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from dataclasses import dataclass
from typing import Literal, Optional

from pydantic import BaseModel, Field

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # keep the Logfire banner out of run output
from pydantic_ai import Agent, ModelRetry, RunContext, ToolOutput
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from scenarios.generate import CATEGORIES

from . import llm
from .agent_raw import SYSTEM_PROMPT
from .tools import check_report, run_tool
from .trace import Trace
from .world import SCENARIOS, World


class Report(BaseModel):
    root_cause_category: Literal[tuple(CATEGORIES)]  # type: ignore[valid-type]
    affected_service: str = Field(description="The service where the root cause is, which may not be the alerted "
                                              "service. Use 'none' if there is no incident.")
    summary: str = Field(description="Two or three sentences: what happened and why.")
    evidence: list[str] = Field(min_length=1, description="2-5 exact quotes copied from tool results.")
    suggested_fix: str
    confidence: Literal["low", "medium", "high"]


@dataclass
class Deps:
    world: World
    trace: Trace
    step: int = 0


agent = Agent(
    deps_type=Deps,
    output_type=ToolOutput(Report, name="submit_report",
                           description="Finish the investigation with your triage report. Call this exactly once, at the end."),
    retries=2,
)


def _tool(ctx: RunContext[Deps], name: str, args: dict) -> str:
    raw = json.dumps({k: v for k, v in args.items() if v is not None})
    t0 = time.perf_counter()
    result = run_tool(ctx.deps.world, name, raw)
    ctx.deps.trace.add("tool_call", step=ctx.deps.step, name=name, args=raw,
                       latency_ms=round((time.perf_counter() - t0) * 1000), result=result)
    return result


@agent.tool
def search_logs(ctx: RunContext[Deps], query: str = "", service: Optional[str] = None,
                level: Optional[Literal["INFO", "WARN", "ERROR"]] = None,
                start: Optional[str] = None, end: Optional[str] = None) -> str:
    """Search the last hour of logs (09:00-10:00 UTC). Case-insensitive substring match on the message.
    Returns a match count and at most the last 20 matching lines. start/end are HH:MM UTC."""
    return _tool(ctx, "search_logs", dict(query=query, service=service, level=level, start=start, end=end))


@agent.tool
def get_metrics(ctx: RunContext[Deps], service: str, metric: Optional[str] = None) -> str:
    """Metrics for one service. Without a metric: every metric's baseline, current and max value.
    With a metric (error_rate, p95_latency_ms, rps, cpu_pct, mem_pct): 5-minute averages across the hour."""
    return _tool(ctx, "get_metrics", dict(service=service, metric=metric))


@agent.tool
def list_deploys(ctx: RunContext[Deps], service: Optional[str] = None) -> str:
    """Recent deploys, config changes, migrations and feature flags, newest first."""
    return _tool(ctx, "list_deploys", dict(service=service))


@agent.tool
def read_runbook(ctx: RunContext[Deps], name: Optional[str] = None) -> str:
    """Read a runbook by name. Without a name, lists the runbooks."""
    return _tool(ctx, "read_runbook", dict(name=name))


@agent.output_validator
def _validate(ctx: RunContext[Deps], report: Report) -> Report:
    args = report.model_dump()
    problems = check_report(args)
    result = "Report accepted." if not problems else "Report rejected: " + "; ".join(problems) + ". Fix and resubmit."
    ctx.deps.trace.add("tool_call", step=ctx.deps.step, name="submit_report", args=json.dumps(args),
                       latency_ms=0, result=result)
    if problems:
        raise ModelRetry(result)
    return report


def run(scenario: str, model: str | None = None, max_steps: int = 15, trace: Trace | None = None,
        client=None) -> dict:
    """Investigate one scenario. Returns {"status", "report", "steps", "totals"}.

    `client` may be a pydantic_ai Model (e.g. TestModel/FunctionModel for offline tests).
    """
    world = World(SCENARIOS / scenario)
    trace = trace or Trace()
    model = model or llm.DEFAULT_MODEL
    # SubAPI emulates tool calls and rejects function.strict, which Pydantic AI sends by default.
    pai_model = client or OpenAIChatModel(model, provider=OpenAIProvider(base_url=llm.BASE_URL, api_key=llm.API_KEY),
                                          profile=OpenAIModelProfile(openai_supports_strict_tool_definition=False))
    deps = Deps(world, trace)
    prompt = "Current time: 2026-12-01 10:00 UTC. Alert:\n" + json.dumps(world.alert, indent=1)
    trace.add("start", scenario=scenario, model=model, max_steps=max_steps)

    try:
        with agent.override(instructions=SYSTEM_PROMPT.format(max_steps=max_steps)):
            report = asyncio.run(_drive(pai_model, prompt, deps, max_steps))
    except UsageLimitExceeded:
        return _finish(trace, "max_steps", None, deps.step)
    except Exception as e:  # noqa: BLE001 - recorded, then the run ends
        trace.add("error", step=deps.step, error=f"{type(e).__name__}: {e}")
        return _finish(trace, "error", None, deps.step)
    return _finish(trace, "submitted", report, deps.step)


async def _drive(pai_model, prompt: str, deps: Deps, max_steps: int) -> dict:
    """Walk the agent graph node by node so each model call gets its own trace event."""
    async with agent.iter(prompt, model=pai_model, deps=deps,
                         usage_limits=UsageLimits(request_limit=max_steps)) as run:
        t0 = None
        async for node in run:
            if Agent.is_model_request_node(node):
                deps.step += 1
                t0 = time.perf_counter()
            elif Agent.is_call_tools_node(node):
                resp = node.model_response
                calls = [p.tool_name for p in resp.parts if getattr(p, "part_kind", "") == "tool-call"]
                text = " ".join(p.content for p in resp.parts if getattr(p, "part_kind", "") == "text") or None
                deps.trace.add("model_call", step=deps.step, model=resp.model_name,
                               latency_ms=round((time.perf_counter() - t0) * 1000) if t0 else None, attempts=1,
                               prompt_tokens=resp.usage.input_tokens, completion_tokens=resp.usage.output_tokens,
                               text=text, tool_calls=calls)
        return run.result.output.model_dump()


def _finish(trace: Trace, status: str, report: dict | None, steps: int) -> dict:
    totals = trace.totals()
    trace.add("final", status=status, report=report, steps=steps, totals=totals)
    return {"status": status, "report": report, "steps": steps, "totals": totals}
