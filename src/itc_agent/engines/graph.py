"""The ITC agent as an explicit LangGraph StateGraph (the framework chosen in DECISIONS.md).

    START -> prepare -> agent --(tool calls)--> tools -> agent ...
                             --(answer, work still pending, < 2 nudges)--> nudge -> agent
                             --(answer, nothing pending)--> END
                             --(step cap hit)--> stop -> END

prepare runs the deterministic exact-match pass in code before the first model call (it saves a
model call, and smaller models sometimes refused to start it). "Pending" means open rows or a
supplier that costs ITC but has no email draft yet.

The graph is small on purpose: every node and edge is visible, which is what the trace shows.
"""

from __future__ import annotations

import time
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from ..config import Settings
from ..prompts import SYSTEM_PROMPT
from ..tools import Workspace, active_tools, run_tool
from .common import task_prompt


MAX_NUDGES = 2


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int
    nudges: int
    stop_reason: str


def make_tools(ws: Workspace, tracer) -> list[StructuredTool]:
    def bind(name: str):
        def call(**kwargs) -> str:
            return run_tool(ws, tracer, name, kwargs)

        return call

    return [
        StructuredTool.from_function(func=bind(t.name), name=t.name, description=t.description, args_schema=t.args)
        for t in active_tools(ws)
    ]


def build_graph(ws: Workspace, tracer, settings: Settings, model: str, max_steps: int):
    tools = make_tools(ws, tracer)
    llm = ChatOpenAI(
        model=model,
        base_url=settings.base_url,
        api_key=settings.api_key,
        timeout=settings.timeout_s,
        max_retries=2,
    ).bind_tools(tools)

    def agent(state: AgentState) -> dict:
        # Tool-argument errors caught by ToolNode never reach run_tool, so surface them in the trace here.
        for m in reversed(state["messages"]):
            if not isinstance(m, ToolMessage):
                break
            if getattr(m, "status", None) == "error":
                tracer.note("tool_error", f"{m.name}: {str(m.content)[:200]}")
        t0 = time.perf_counter()
        msg = llm.invoke(state["messages"])
        usage = msg.usage_metadata or {}
        tracer.llm_call(
            (time.perf_counter() - t0) * 1000,
            usage.get("input_tokens"),
            usage.get("output_tokens"),
            [{"name": c["name"], "args": c["args"]} for c in msg.tool_calls],
            msg.content if isinstance(msg.content, str) else str(msg.content),
            msg.response_metadata.get("finish_reason"),
        )
        return {"messages": [msg], "steps": state["steps"] + 1}

    def prepare(state: AgentState) -> dict:
        """Deterministic first step, done by code and shown to the model as a completed tool call."""
        if "reconcile_exact" in ws.disabled_tools:
            return {}
        result = run_tool(ws, tracer, "reconcile_exact", {})
        call_id = "prepare_reconcile_exact"
        return {
            "messages": [
                AIMessage(content="", tool_calls=[{"name": "reconcile_exact", "args": {}, "id": call_id, "type": "tool_call"}]),
                ToolMessage(content=result, tool_call_id=call_id, name="reconcile_exact"),
            ]
        }

    def route(state: AgentState) -> str:
        last = state["messages"][-1]
        if getattr(last, "tool_calls", None):
            return "stop" if state["steps"] >= max_steps else "tools"
        if ws.pending_work() and state["nudges"] < MAX_NUDGES and state["steps"] < max_steps:
            return "nudge"
        return END

    def nudge(state: AgentState) -> dict:
        todo = ws.pending_work()
        tracer.note("guard", f"agent tried to finish with work pending; nudge {state['nudges'] + 1}/{MAX_NUDGES}", pending=todo)
        text = (
            "Not finished yet. Still to do:\n- " + "\n- ".join(todo) + "\n"
            "Every tool in your tool list is available in this session: call it directly now. "
            "When nothing is left, reply with the short summary."
        )
        return {"messages": [HumanMessage(text)], "nudges": state["nudges"] + 1}

    def stop(state: AgentState) -> dict:
        tracer.note("guard", f"max_steps={max_steps} reached; stopping")
        return {"stop_reason": "max_steps"}

    g = StateGraph(AgentState)
    g.add_node("prepare", prepare)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode(tools, handle_tool_errors=True))
    g.add_node("nudge", nudge)
    g.add_node("stop", stop)
    g.add_edge(START, "prepare")
    g.add_edge("prepare", "agent")
    g.add_conditional_edges("agent", route, {"tools": "tools", "nudge": "nudge", "stop": "stop", END: END})
    g.add_edge("tools", "agent")
    g.add_edge("nudge", "agent")
    g.add_edge("stop", END)
    return g.compile()


def run_graph(ws: Workspace, tracer, settings: Settings, model: str, max_steps: int) -> tuple[str, str]:
    app = build_graph(ws, tracer, settings, model, max_steps)
    init: AgentState = {
        "messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(task_prompt(ws))],
        "steps": 0,
        "nudges": 0,
        "stop_reason": "",
    }
    final = app.invoke(init, config={"recursion_limit": max_steps * 3 + 10})
    if final.get("stop_reason") == "max_steps":
        return "", "max_steps"
    last = final["messages"][-1]
    return (last.content if isinstance(last.content, str) else str(last.content)), "completed"


def mermaid(settings: Settings | None = None) -> str:
    """Graph diagram for the README (no model call needed)."""
    from ..data import CaseData

    empty = Workspace(CaseData(name="x", client_name="x", client_gstin="x", period="x", books=[], gstr2b=[], gstr2b_next=[], suppliers={}))
    return build_graph(empty, None, settings or Settings(), "claude", 1).get_graph().draw_mermaid()
