"""Pydantic AI version of the triage agent: the Week 2 framework.

Same prompt, tools, Trace events and run() interface as agent_raw, and every tool call goes
through the same Harness (triage/harness.py), so validation, loop detection, proposal-only
write tools, the evidence self-check and the budgets behave identically in both agents.

What Pydantic AI owns here: the loop, the typed final report (submit_report is a ToolOutput
validated as a pydantic model, then self-checked by the harness), history processing (a ProcessHistory
capability stubs old tool results when the prompt grows) and output retries. Two things are added
around it:
- tools are registered with Tool.from_schema from the JSON schemas in tools.py, so the model
  sees the same enums as the raw agent and the harness does the argument validation;
- RetryingModel wraps the model so SubAPI's 429/5xx/timeouts are retried with the same
  backoff as llm.chat, and each wait is written to the trace as a `retry` event.
"""
from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import time
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # keep the Logfire banner out of run output
from openai import AsyncOpenAI
from pydantic_ai import Agent, ModelRetry, RunContext, Tool, ToolOutput
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.exceptions import ModelAPIError, ModelHTTPError, UsageLimitExceeded
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolCallPart, ToolReturnPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.profiles.openai import OpenAIModelProfile
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from scenarios.generate import CATEGORIES

from . import harness as _harness
from . import llm
from .agent_raw import SYSTEM_PROMPT
from .harness import Harness
from .tools import TOOLS, active_tools
from .trace import Trace

_sleep = asyncio.sleep  # tests replace this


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
    h: Harness
    step: int = 0
    trimmed: set = field(default_factory=set)  # tool_call_ids already stubbed by the history processor


# ---- tools: the JSON schemas from tools.py, every call run by the harness ------------------------
def _make_tool(spec: dict) -> Tool:
    name = spec["function"]["name"]

    def call(ctx: RunContext[Deps], **kwargs) -> str:
        return ctx.deps.h.tool(ctx.deps.step, name, kwargs)

    # sequential: calls run one at a time, in order, so loop detection and the trace stay deterministic
    return Tool.from_schema(call, name=name, description=spec["function"]["description"],
                            json_schema=spec["function"]["parameters"], takes_ctx=True, sequential=True)


def _trim_old_tool_results(ctx: RunContext[Deps], messages: list) -> list:
    """History processor: the Pydantic AI form of harness.trim_history.

    When the estimated prompt passes the budget, older tool results (not those of the last two
    model turns) are replaced, oldest first, by a one-line stub. Each new trim is traced as a
    `guardrail` budget event.
    """
    budget, keep_steps = _harness.CONTEXT_BUDGET_TOKENS, 2
    if _estimate(messages) <= budget:
        return messages
    turns = [i for i, m in enumerate(messages)
             if isinstance(m, ModelResponse) and any(isinstance(p, ToolCallPart) for p in m.parts)]
    if len(turns) <= keep_steps:
        return messages
    protect_from = turns[-keep_steps]
    out, trimmed = list(messages), []
    for i in range(protect_from):
        m = out[i]
        if not isinstance(m, ModelRequest):
            continue
        parts = []
        for p in m.parts:
            content = p.content if isinstance(p, ToolReturnPart) else None
            if (isinstance(content, str) and len(content) > 200 and not content.startswith("[trimmed")
                    and _estimate(out) > budget):
                p = dataclasses.replace(p, content=f"[trimmed: {p.tool_name} result, {len(content)} chars; "
                                                   "call again if needed]")
                if p.tool_call_id not in ctx.deps.trimmed:
                    ctx.deps.trimmed.add(p.tool_call_id)
                    trimmed.append(f"{p.tool_name} ({len(content)} chars)")
            parts.append(p)
        out[i] = dataclasses.replace(m, parts=parts)
    if trimmed:
        ctx.deps.h.trace.add("guardrail", step=ctx.deps.step, kind="budget",
                             detail="context trimmed: " + ", ".join(trimmed))
    return out


def _estimate(messages: list) -> int:
    chars = 0
    for m in messages:
        for p in m.parts:
            content = getattr(p, "content", None) or getattr(p, "args", None) or ""
            chars += len(content if isinstance(content, str) else json.dumps(content, default=str))
    return chars // 4


agent = Agent(
    deps_type=Deps,
    tools=[_make_tool(t) for t in TOOLS if t["function"]["name"] != "submit_report"],
    output_type=ToolOutput(Report, name="submit_report",
                           description="Finish the investigation with your triage report. Call this exactly once, at the end."),
    capabilities=[ProcessHistory(_trim_old_tool_results)],
    retries=3,  # tool-argument and output retries (e.g. a self-check rejection)
)


@agent.output_validator
def _self_check(ctx: RunContext[Deps], report: Report) -> Report:
    """The harness checks the report (including the evidence self-check) and traces it."""
    result = ctx.deps.h.tool(ctx.deps.step, "submit_report", report.model_dump())
    if not ctx.deps.h.report:
        raise ModelRetry(result)
    return report


# ---- retries ---------------------------------------------------------------------------------------
class RetryingModel(WrapperModel):
    """Retries a model request the way llm.chat does, and reports each wait through on_retry.

    Pydantic AI's OpenAI model uses its own HTTP client, so llm.chat's retry never runs for it.
    The inner OpenAI client is built with max_retries=0, so this is the only retry layer.
    """

    def __init__(self, wrapped, on_retry=None, max_attempts: int | None = None):
        super().__init__(wrapped)
        self.on_retry, self.max_attempts = on_retry, max_attempts or llm.MAX_ATTEMPTS
        self.last_attempts, self.last_latency_ms = 0, None

    async def request(self, messages, model_settings, model_request_parameters):
        attempts = 0
        while True:
            attempts += 1
            t0 = time.perf_counter()
            try:
                resp = await self.wrapped.request(messages, model_settings, model_request_parameters)
                self.last_attempts, self.last_latency_ms = attempts, round((time.perf_counter() - t0) * 1000)
                return resp
            except ModelHTTPError as e:
                if attempts >= self.max_attempts:
                    raise
                if e.status_code == 429:
                    wait = float((e.headers or {}).get("retry-after") or llm.backoff(attempts))
                    if wait > llm.MAX_RETRY_AFTER_S:
                        raise
                elif e.status_code in llm.RETRY_STATUS:
                    wait = llm.backoff(attempts)
                else:
                    raise  # 400, 401...: retrying won't fix it
                error = f"{e.status_code}: {e}"
            except ModelAPIError as e:  # connection errors and timeouts carry no status code
                if attempts >= self.max_attempts or not _is_transport_error(e):
                    raise
                wait, error = llm.backoff(attempts), f"{type(e).__name__}: {e}"
            if self.on_retry:
                self.on_retry(attempts, error[:300], wait)
            await _sleep(wait)


def _is_transport_error(e: ModelAPIError) -> bool:
    import pydantic_ai.exceptions as exc
    kinds = tuple(k for k in (getattr(exc, "ModelConnectionError", None), getattr(exc, "ModelTimeoutError", None)) if k)
    return isinstance(e, kinds)


def make_model(model: str):
    # SubAPI emulates tool calls and rejects function.strict, which Pydantic AI sends by default.
    client = AsyncOpenAI(base_url=llm.BASE_URL, api_key=llm.API_KEY, max_retries=0,
                         timeout=float(os.getenv("TRIAGE_TIMEOUT_S", "200")))
    return OpenAIChatModel(model, provider=OpenAIProvider(openai_client=client),
                           profile=OpenAIModelProfile(openai_supports_strict_tool_definition=False))


# ---- the run -----------------------------------------------------------------------------------------
def run(scenario: str, model: str | None = None, max_steps: int = 15, trace: Trace | None = None,
        client=None, max_tokens: int | None = None, max_cost_usd: float | None = None) -> dict:
    """Investigate one scenario. Returns {"status", "report", "steps", "totals", "proposals"}.

    status: submitted | max_steps | loop | budget | error
    `client` may be a pydantic_ai Model (e.g. TestModel/FunctionModel for offline tests).
    """
    trace = trace or Trace()
    model = model or llm.DEFAULT_MODEL
    limits = {k: v for k, v in (("max_tokens", max_tokens), ("max_cost_usd", max_cost_usd)) if v is not None}
    deps = Deps(Harness(scenario, trace, model, **limits))
    on_retry = lambda attempt, error, wait: trace.add(  # noqa: E731
        "retry", step=deps.step, attempt=attempt, error=error, wait_s=wait)
    pai_model = RetryingModel(client or make_model(model), on_retry=on_retry)
    prompt = "Current time: 2026-12-01 10:00 UTC. Alert:\n" + json.dumps(deps.h.world.alert, indent=1)
    trace.add("start", scenario=scenario, model=model, max_steps=max_steps)

    try:
        tools = [_make_tool(t) for t in active_tools() if t["function"]["name"] != "submit_report"]
        with agent.override(instructions=SYSTEM_PROMPT.format(max_steps=max_steps), tools=tools):
            status = asyncio.run(_drive(pai_model, model, prompt, deps, max_steps))
    except UsageLimitExceeded:
        status = "max_steps"
    except Exception as e:  # noqa: BLE001 - recorded, then the run ends
        trace.add("error", step=deps.step, error=f"{type(e).__name__}: {e}")
        status = "error"
    if deps.h.report and status not in ("budget", "loop"):
        status = "submitted"
    return deps.h.finish(status, deps.step)


async def _drive(pai_model: RetryingModel, model: str, prompt: str, deps: Deps, max_steps: int) -> str:
    """Walk the agent graph node by node: one model_call event per model response, and a check of the
    harness budgets and loop guard after every step."""
    async with agent.iter(prompt, model=pai_model, deps=deps,
                         usage_limits=UsageLimits(request_limit=max_steps)) as run:
        async for node in run:
            if Agent.is_model_request_node(node):
                deps.step += 1
                if deps.h.stop:  # the loop guard fired during the previous tool calls
                    return deps.h.stop
            elif Agent.is_call_tools_node(node):
                resp = node.model_response
                calls = [p.tool_name for p in resp.parts if isinstance(p, ToolCallPart)]
                text = " ".join(p.content for p in resp.parts if getattr(p, "part_kind", "") == "text") or None
                deps.h.trace.add("model_call", step=deps.step, model=model, latency_ms=pai_model.last_latency_ms,
                                 attempts=pai_model.last_attempts, prompt_tokens=resp.usage.input_tokens,
                                 completion_tokens=resp.usage.output_tokens, text=text, tool_calls=calls)
                if deps.h.over_budget(deps.step):
                    return "budget"
        return "submitted" if deps.h.report else ("loop" if deps.h.stop else "max_steps")
