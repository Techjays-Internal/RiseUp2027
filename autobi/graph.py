"""The agent loop on LangGraph, used for both modes:

- onboard: explore every source and save a data profile (has the save_profile tool);
- ask: answer one question with the profile and the user's notes in the system prompt.

    START -> model --(stop_reason == tool_use and steps left)--> tools -> model
                   \\-(otherwise)-------------------------------> END
"""

from __future__ import annotations

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import llm
from .sources import Workspace
from .tools import ANSWER_TOOLS, ONBOARD_TOOLS, execute
from .trace import Trace


class AgentState(TypedDict):
    messages: list
    steps: int
    max_steps: int
    model: str
    system: str
    tools: list
    workspace: Workspace
    last_response: Any
    trace: Trace


def model_node(state: AgentState) -> dict:
    response, ms = llm.call_model(state["messages"], state["system"], state["tools"], state["model"])
    state["trace"].model_call(response, ms)
    return {
        "messages": state["messages"] + [{"role": "assistant", "content": response.content}],
        "steps": state["steps"] + 1,
        "last_response": response,
    }


def tools_node(state: AgentState) -> dict:
    results = []
    for block in state["last_response"].content:
        if block.type == "tool_use":
            text, is_error, ms = execute(state["workspace"], block.name, block.input)
            state["trace"].tool_call(block.name, block.input, text, is_error, ms)
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
    # All results of one turn go back in a single user message.
    return {"messages": state["messages"] + [{"role": "user", "content": results}]}


def route_after_model(state: AgentState) -> str:
    if state["last_response"].stop_reason == "tool_use" and state["steps"] < state["max_steps"]:
        return "tools"
    return END


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("model", model_node)
    graph.add_node("tools", tools_node)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route_after_model, {"tools": "tools", END: END})
    graph.add_edge("tools", "model")
    return graph.compile()


_GRAPH = build_graph()


def _context(ws: Workspace) -> str:
    notes = ws.notes or "(none)"
    profile = ws.profile_path.read_text() if ws.profile_path and ws.profile_path.exists() else None
    profile = profile or "(no profile yet: explore the sources with the tools)"
    return f"\n\n# The user's notes\n{notes}\n\n# Data profile\n{profile}"


def _run(ws: Workspace, prompt: str, system: str, tools: list, engine: str, model: str, max_steps: int) -> Trace:
    trace = Trace(question=prompt, engine=engine, model=model)
    final = _GRAPH.invoke(
        {"messages": [{"role": "user", "content": prompt}], "steps": 0, "max_steps": max_steps,
         "model": model, "system": system, "tools": tools, "workspace": ws, "last_response": None,
         "trace": trace},
        {"recursion_limit": 2 * max_steps + 4},
    )
    response = final["last_response"]
    if response.stop_reason == "tool_use":
        trace.stopped_by = "max_steps"
        trace.answer = "I could not finish within the step limit.\nANSWER: UNKNOWN"
    else:
        trace.stopped_by = response.stop_reason
        trace.answer = llm.final_text(response)
    trace.save()
    return trace


def ask(ws: Workspace, question: str, model: str = llm.MODEL, max_steps: int = llm.MAX_STEPS) -> Trace:
    return _run(ws, question, llm.ANSWER_SYSTEM + _context(ws), ANSWER_TOOLS, "ask", model, max_steps)


def onboard(ws: Workspace, model: str = llm.MODEL, max_steps: int = llm.ONBOARD_MAX_STEPS) -> Trace:
    notes = ws.notes or "(none)"
    prompt = "Onboard this workspace: explore every source and save the data profile."
    return _run(ws, prompt, llm.ONBOARD_SYSTEM + f"\n\n# The user's notes\n{notes}", ONBOARD_TOOLS,
                "onboard", model, max_steps)
