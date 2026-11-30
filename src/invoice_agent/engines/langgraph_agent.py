"""The agent as an explicit LangGraph state machine (default engine).

Graph:  START -> model -> (tool calls? -> tools -> decided? -> END | model)
                       -> (prose answer -> nudge -> model)
Reuses tools.py (dispatcher + decision validation), the system prompt and the Trace format.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Annotated, TypedDict

import openai
from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from .. import tools
from ..config import Settings
from ..prompts import SYSTEM_PROMPT, user_message
from ..raw_loop import NUDGE
from ..trace import Trace, ms_since


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
    decision: dict | None
    error: str | None


def build_graph(settings: Settings, trace: Trace, invoice_path: str):
    llm = ChatOpenAI(
        model=settings.model, base_url=settings.base_url, api_key=settings.api_key,
        timeout=settings.timeout_s, max_retries=0, use_responses_api=False,
    ).bind_tools(tools.TOOL_SCHEMAS, tool_choice="auto")

    def call_model(state: State) -> dict:
        step = state["model_calls"] + 1
        t0 = time.perf_counter()
        try:
            msg: AIMessage = llm.invoke(state["messages"])
        except openai.APIError as e:
            trace.add(step=step, type="model_call", latency_ms=ms_since(t0), error=str(e))
            return {"model_calls": step, "error": f"model call failed: {e}"}
        usage = msg.usage_metadata or {}
        calls = [{"name": c["name"], "arguments": json.dumps(c["args"])} for c in msg.tool_calls]
        calls += [{"name": c.get("name"), "arguments": c.get("args"), "invalid": c.get("error")}
                  for c in msg.invalid_tool_calls]
        trace.add(step=step, type="model_call", latency_ms=ms_since(t0),
                  prompt_tokens=usage.get("input_tokens"), completion_tokens=usage.get("output_tokens"),
                  finish_reason=msg.response_metadata.get("finish_reason"),
                  content=msg.content or None, tool_calls=calls)
        return {"messages": [msg], "model_calls": step}

    def run_tools(state: State) -> dict:
        ai: AIMessage = state["messages"][-1]
        step = state["model_calls"]
        out: list[AnyMessage] = []
        for c in ai.tool_calls:
            t0 = time.perf_counter()
            raw = json.dumps(c["args"])
            if c["name"] == "submit_decision":
                decision, err = tools.validate_decision(raw, invoice_path)
                trace.add(step=step, type="tool_call", name=c["name"], arguments=raw,
                          latency_ms=ms_since(t0), result=decision, error=err)
                if err is None:
                    return {"messages": out, "decision": decision}
                result = {"error": f"decision rejected: {err}. Fix it and call submit_decision again."}
            else:
                result, err = tools.call_tool(c["name"], raw)
                trace.add(step=step, type="tool_call", name=c["name"], arguments=raw,
                          latency_ms=ms_since(t0), result=result, error=err)
            out.append(ToolMessage(content=json.dumps(result), tool_call_id=c["id"]))
        for c in ai.invalid_tool_calls:  # unparseable arguments: tell the model
            out.append(ToolMessage(content=json.dumps({"error": f"invalid arguments: {c.get('error')}"}),
                                   tool_call_id=c["id"]))
        return {"messages": out}

    def nudge(_: State) -> dict:
        return {"messages": [HumanMessage(NUDGE)]}

    def after_model(state: State) -> str:
        if state["error"] or state["model_calls"] >= settings.max_steps and not _has_calls(state):
            return END
        return "tools" if _has_calls(state) else "nudge"

    def after_tools(state: State) -> str:
        if state["decision"] is not None or state["model_calls"] >= settings.max_steps:
            return END
        return "model"

    g = StateGraph(State)
    g.add_node("model", call_model)
    g.add_node("tools", run_tools)
    g.add_node("nudge", nudge)
    g.add_edge(START, "model")
    g.add_conditional_edges("model", after_model, ["tools", "nudge", END])
    g.add_conditional_edges("tools", after_tools, ["model", END])
    g.add_edge("nudge", "model")
    return g.compile()


def _has_calls(state: State) -> bool:
    last = state["messages"][-1]
    return isinstance(last, AIMessage) and bool(last.tool_calls or last.invalid_tool_calls)


def run_agent(invoice_path: str, settings: Settings,
              on_event: Callable[[dict], None] | None = None) -> Trace:
    trace = Trace(engine="langgraph", model=settings.model, invoice=invoice_path, on_event=on_event)
    graph = build_graph(settings, trace, invoice_path)
    final = graph.invoke(
        {"messages": [SystemMessage(SYSTEM_PROMPT), HumanMessage(user_message(invoice_path))],
         "model_calls": 0, "decision": None, "error": None},
        {"recursion_limit": settings.max_steps * 3 + 5},
    )
    if final["decision"] is not None:
        return trace.finish("completed", decision=final["decision"])
    if final["error"]:
        return trace.finish("error", error=final["error"])
    return trace.finish("max_steps_exceeded",
                        error=f"no valid decision after {settings.max_steps} model calls")
