"""The support graph: plan → tools → plan … → summarise."""

from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from support.agent import plan_reply
from support.tools import TOOLS
from support.utils.llm import GatewayClient

TOOLS_BY_NAME = {t.name: t for t in TOOLS}


class SupportState(TypedDict, total=False):
    messages: list
    summary: str


def run_tools(state: SupportState) -> dict:
    last = state["messages"][-1]
    results = []
    for call in getattr(last, "tool_calls", []) or []:
        results.append(TOOLS_BY_NAME[call["name"]].invoke(call["args"]))
    return {"messages": [*state["messages"], {"role": "tool", "content": str(results)}]}


def summarize(state: SupportState) -> dict:
    text = "\n".join(str(m) for m in state["messages"])
    return {"summary": GatewayClient().complete(f"Summarise this conversation:\n{text}")}


def route(state: SupportState) -> str:
    last = state["messages"][-1]
    return "tools" if getattr(last, "tool_calls", None) else "summarize"


def build_graph():
    g = StateGraph(SupportState)
    g.add_node("plan_reply", plan_reply)
    g.add_node("tools", run_tools)
    g.add_node("summarize", summarize)
    g.add_edge(START, "plan_reply")
    g.add_conditional_edges("plan_reply", route, {"tools": "tools", "summarize": "summarize"})
    g.add_edge("tools", "plan_reply")
    g.add_edge("summarize", END)
    return g.compile(checkpointer=MemorySaver())
