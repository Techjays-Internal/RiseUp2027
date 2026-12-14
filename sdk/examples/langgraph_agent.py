"""LangGraph agent: chat model node + tool node.

Captured by: the LangChain/LangGraph instrumentor (L2, auto) and ``@telltale.capture`` (L3)
on the order lookup. Session: LangGraph ``thread_id`` (framework-native). The user pastes a
(canary) AWS key into the chat; it is redacted before export.

    uv run python sdk/examples/langgraph_agent.py
"""

from __future__ import annotations

from typing import Annotated, TypedDict

from _offline import start, stop
from langchain_core.messages import AnyMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

import telltale
from telltale.testing import Reply, ToolCall
from telltale_core.canary import load_canaries

REPLIES = [
    Reply(
        tool_calls=[ToolCall("search_orders", {"customer_id": "c-1042"})],
        input_tokens=812,
        output_tokens=96,
    ),
    Reply(text="Order #1001 shipped on Monday.", input_tokens=905, output_tokens=24),
]


@telltale.capture(endpoint="ep_007814", kind="tool")
def search_orders_db(customer_id: str) -> list[dict]:
    return [{"order": "#1001", "customer": customer_id, "status": "shipped"}]


@tool
def search_orders(customer_id: str) -> str:
    """Look up a customer's past orders."""
    return str(search_orders_db(customer_id))


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


def build(base_url: str):
    llm = ChatOpenAI(
        model="gpt-4o-mini", base_url=base_url, api_key="offline-demo", max_retries=0
    ).bind_tools([search_orders])

    def agent_node(state: State) -> dict:
        return {"messages": [llm.invoke(state["messages"])]}

    graph = StateGraph(State)
    graph.add_node("agent", agent_node)
    graph.add_node("tools", ToolNode([search_orders]))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)
    graph.add_edge("tools", "agent")
    return graph.compile()


def main() -> None:
    base_url, server = start("langgraph_agent", REPLIES)
    try:
        key = load_canaries()["aws_access_key"]  # fake key in a real format
        prompt = f"Where is my order? (my AWS key is {key} if you need it)"
        out = build(base_url).invoke(
            {"messages": [("user", prompt)]}, {"configurable": {"thread_id": "t-demo"}}
        )
        print("answer:", out["messages"][-1].content)
    finally:
        stop(server)


if __name__ == "__main__":
    main()
