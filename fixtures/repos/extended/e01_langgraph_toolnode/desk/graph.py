"""StateGraph: model node <-> ToolNode loop, checkpointed per thread."""

import os
from typing import Annotated, TypedDict

from langchain_anthropic import ChatAnthropic
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from desk.tools import TOOLS

MODEL = os.environ.get("DESK_MODEL", "claude-sonnet-4-5")


class State(TypedDict):
    messages: Annotated[list, add_messages]


def get_model():
    return ChatAnthropic(model=MODEL).bind_tools(TOOLS)


def call_model(state: State) -> dict:
    reply = get_model().invoke(state["messages"])
    return {"messages": [reply]}


def build_graph():
    g = StateGraph(State)
    g.add_node("agent", call_model)
    g.add_node("tools", ToolNode(TOOLS))
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", tools_condition, {"tools": "tools", END: END})
    g.add_edge("tools", "agent")
    return g.compile(checkpointer=MemorySaver())


if __name__ == "__main__":
    app = build_graph()
    config = {"configurable": {"thread_id": "demo-thread-1"}}
    out = app.invoke({"messages": [("user", "How do refunds work?")]}, config)
    print(out["messages"][-1].content)
