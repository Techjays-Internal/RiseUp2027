"""LangGraph version of the triage agent (Week 1 spike).

Same tools, prompt, Trace events and return value as agent_raw; the loop is a two-node graph:
model -> tools -> model ... -> END on an accepted submit_report or max_steps.
"""
from __future__ import annotations

import json
import os
import time
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from . import llm
from .agent_raw import NUDGE, SYSTEM_PROMPT, _finish
from .tools import TOOLS, check_report, run_tool
from .trace import Trace
from .world import SCENARIOS, World


class State(TypedDict):
    messages: Annotated[list, add_messages]
    step: int
    report: dict | None
    error: str | None


def make_model(model: str) -> ChatOpenAI:
    # No temperature/max_tokens: SubAPI rejects them with 400.
    return ChatOpenAI(model=model, base_url=llm.BASE_URL, api_key=llm.API_KEY, max_retries=0,
                      timeout=float(os.getenv("TRIAGE_TIMEOUT_S", "200")))


def run(scenario: str, model: str | None = None, max_steps: int = 15, trace: Trace | None = None,
        client=None) -> dict:
    """Investigate one scenario. Returns {"status", "report", "steps", "totals"}."""
    world = World(SCENARIOS / scenario)
    trace = trace or Trace()
    model = model or llm.DEFAULT_MODEL
    chat = (client or make_model(model)).bind_tools(TOOLS, tool_choice="required")
    trace.add("start", scenario=scenario, model=model, max_steps=max_steps)

    def call_model(state: State) -> dict:
        step = state["step"] + 1
        t0 = time.perf_counter()
        try:
            msg: AIMessage = chat.invoke(state["messages"])
        except Exception as e:  # noqa: BLE001 - recorded, then the run ends
            trace.add("error", step=step, error=f"{type(e).__name__}: {e}")
            return {"step": step, "error": str(e)}
        usage = msg.usage_metadata or {}
        calls = msg.tool_calls + msg.invalid_tool_calls
        trace.add("model_call", step=step, model=model, latency_ms=round((time.perf_counter() - t0) * 1000),
                  attempts=1, prompt_tokens=usage.get("input_tokens"), completion_tokens=usage.get("output_tokens"),
                  text=msg.content or None, tool_calls=[c["name"] for c in calls])
        out = {"step": step, "messages": [msg]}
        if not calls:  # prose reply: push it back to the tools
            out["messages"].append(HumanMessage(NUDGE))
        return out

    def call_tools(state: State) -> dict:
        msg: AIMessage = state["messages"][-1]
        results, report = [], None
        for c in msg.tool_calls + msg.invalid_tool_calls:
            raw = c["args"] if isinstance(c["args"], str) else json.dumps(c["args"])
            t0 = time.perf_counter()
            if c["name"] == "submit_report":
                args = c["args"] if isinstance(c["args"], dict) else None
                problems = check_report(args) if args is not None else ["arguments must be a JSON object"]
                result = "Report accepted." if not problems else "Report rejected: " + "; ".join(problems) + ". Fix and resubmit."
                report = report or (args if not problems else None)
            else:
                result = run_tool(world, c["name"], raw)
            trace.add("tool_call", step=state["step"], name=c["name"], args=raw,
                      latency_ms=round((time.perf_counter() - t0) * 1000), result=result)
            results.append(ToolMessage(result, tool_call_id=c["id"]))
        return {"messages": results, "report": report}

    def after_model(state: State) -> str:
        if state["error"]:
            return END
        if isinstance(state["messages"][-1], AIMessage):
            return "tools"
        return "model" if state["step"] < max_steps else END

    def after_tools(state: State) -> str:
        return END if state["report"] or state["step"] >= max_steps else "model"

    g = StateGraph(State)
    g.add_node("model", call_model)
    g.add_node("tools", call_tools)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", after_model, ["tools", "model", END])
    g.add_conditional_edges("tools", after_tools, ["model", END])
    graph = g.compile()

    init = {"messages": [
        SystemMessage(SYSTEM_PROMPT.format(max_steps=max_steps)),
        HumanMessage("Current time: 2026-12-01 10:00 UTC. Alert:\n" + json.dumps(world.alert, indent=1)),
    ], "step": 0, "report": None, "error": None}
    final = graph.invoke(init, {"recursion_limit": 2 * max_steps + 5})

    if final["error"]:
        return _finish(trace, "error", None, final["step"])
    if final["report"]:
        return _finish(trace, "submitted", final["report"], final["step"])
    return _finish(trace, "max_steps", None, max_steps)
