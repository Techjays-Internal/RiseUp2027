"""Spike: the triage agent on Google ADK (LlmAgent + Runner), model via LiteLlm -> SubAPI.

Same interface and Trace events as agent_raw. ADK owns the loop; callbacks record each
model call (tokens, latency) and tool call (args, full result) into the Trace.
"""
from __future__ import annotations

import asyncio
import json
import time
from typing import Optional

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.adk.tools import ToolContext
from google.genai import types

from . import llm
from .agent_raw import SYSTEM_PROMPT
from .tools import check_report, run_tool
from .trace import Trace
from .world import SCENARIOS, World


def _build_tools(world: World, state: dict):
    def _call(tool_name: str, /, **kw) -> str:
        return run_tool(world, tool_name, json.dumps({k: v for k, v in kw.items() if v is not None}))

    def search_logs(query: Optional[str] = None, service: Optional[str] = None, level: Optional[str] = None,
                    start: Optional[str] = None, end: Optional[str] = None) -> str:
        """Search the last hour of logs (09:00-10:00 UTC). Case-insensitive substring match on the message.
        Returns a match count and at most the last 20 matching lines. level is INFO, WARN or ERROR;
        start/end are HH:MM UTC."""
        return _call("search_logs", query=query, service=service, level=level, start=start, end=end)

    def get_metrics(service: str, metric: Optional[str] = None) -> str:
        """Metrics for one service. Without a metric: every metric's baseline, current and max value.
        With a metric (e.g. error_rate, p95_latency_ms, rps, cpu_pct, mem_pct): 5-minute averages."""
        return _call("get_metrics", service=service, metric=metric)

    def list_deploys(service: Optional[str] = None) -> str:
        """Recent deploys, config changes, migrations and feature flags, newest first."""
        return _call("list_deploys", service=service)

    def read_runbook(name: Optional[str] = None) -> str:
        """Read a runbook by name. Without a name, lists the runbooks."""
        return _call("read_runbook", name=name)

    def submit_report(root_cause_category: str, affected_service: str, summary: str, evidence: list[str],
                      suggested_fix: str, confidence: str, tool_context: ToolContext) -> str:
        """Finish the investigation with your triage report. Call this exactly once, at the end.
        evidence: 2-5 exact quotes copied from tool results. confidence: low, medium or high."""
        args = dict(root_cause_category=root_cause_category, affected_service=affected_service, summary=summary,
                    evidence=evidence, suggested_fix=suggested_fix, confidence=confidence)
        problems = check_report(args)
        if problems:
            return "Report rejected: " + "; ".join(problems) + ". Fix and resubmit."
        state["report"] = args
        tool_context.actions.skip_summarization = True  # end the turn: no model call after this
        return "Report accepted."

    return [search_logs, get_metrics, list_deploys, read_runbook, submit_report]


def run(scenario: str, model: str | None = None, max_steps: int = 15, trace: Trace | None = None,
        client=None) -> dict:
    """Investigate one scenario. Returns {"status", "report", "steps", "totals"}. `client` is unused."""
    return asyncio.run(_run(scenario, model or llm.DEFAULT_MODEL, max_steps, trace or Trace()))


async def _run(scenario: str, model: str, max_steps: int, trace: Trace) -> dict:
    world = World(SCENARIOS / scenario)
    state: dict = {"step": 0, "t0": 0.0, "t_tool": {}, "report": None}

    def before_model(callback_context, llm_request):
        state["step"] += 1
        state["t0"] = time.perf_counter()

    def after_model(callback_context, llm_response):
        u = llm_response.usage_metadata
        parts = (llm_response.content.parts if llm_response.content else None) or []
        trace.add("model_call", step=state["step"], model=model,
                  latency_ms=round((time.perf_counter() - state["t0"]) * 1000), attempts=1,
                  prompt_tokens=u.prompt_token_count if u else None,
                  completion_tokens=u.candidates_token_count if u else None,
                  text="".join(p.text for p in parts if p.text) or None,
                  tool_calls=[p.function_call.name for p in parts if p.function_call])

    def before_tool(tool, args, tool_context):
        state["t_tool"][tool_context.function_call_id] = time.perf_counter()

    def after_tool(tool, args, tool_context, tool_response):
        t0 = state["t_tool"].pop(tool_context.function_call_id, time.perf_counter())
        result = tool_response.get("result", tool_response) if isinstance(tool_response, dict) else tool_response
        trace.add("tool_call", step=state["step"], name=tool.name, args=json.dumps(args),
                  latency_ms=round((time.perf_counter() - t0) * 1000), result=str(result))

    agent = LlmAgent(
        name="triage",
        model=LiteLlm(model=f"openai/{model}", api_base=llm.BASE_URL, api_key=llm.API_KEY),
        instruction=SYSTEM_PROMPT.format(max_steps=max_steps).replace("{", "{{").replace("}", "}}"),
        tools=_build_tools(world, state),
        before_model_callback=before_model, after_model_callback=after_model,
        before_tool_callback=before_tool, after_tool_callback=after_tool,
    )
    runner = InMemoryRunner(agent=agent, app_name="triage")
    session = await runner.session_service.create_session(app_name="triage", user_id="oncall")
    msg = types.Content(role="user", parts=[types.Part(
        text="Current time: 2026-12-01 10:00 UTC. Alert:\n" + json.dumps(world.alert, indent=1))])
    trace.add("start", scenario=scenario, model=model, max_steps=max_steps)
    status = "max_steps"
    try:
        async for _ in runner.run_async(user_id="oncall", session_id=session.id, new_message=msg,
                                        run_config=RunConfig(max_llm_calls=max_steps)):
            if state["report"]:
                status = "submitted"
                break
        else:
            if not state["report"] and state["step"] < max_steps:
                status = "no_report"  # model stopped with prose; ADK has no tool_choice=required
    except Exception as e:  # noqa: BLE001 - recorded, then the run ends (incl. max_llm_calls exceeded)
        msg_ = f"{type(e).__name__}: {e}"
        trace.add("error", step=state["step"], error=msg_)
        status = "max_steps" if "max_llm_calls" in msg_.lower() or "LlmCallsLimit" in msg_ else "error"
    totals = trace.totals()
    trace.add("final", status=status, report=state["report"], steps=state["step"], totals=totals)
    return {"status": status, "report": state["report"], "steps": state["step"], "totals": totals}
