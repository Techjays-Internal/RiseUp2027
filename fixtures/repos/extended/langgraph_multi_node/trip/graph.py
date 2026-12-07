"""Graph wiring: research ⇄ tools → writer."""

import sys
import uuid
from typing import TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from trip.nodes.research import research_node
from trip.nodes.tools_node import tools_node
from trip.nodes.writer import write_itinerary


class TripState(TypedDict, total=False):
    messages: list
    flights: list
    itinerary: str


def route(state: TripState) -> str:
    return "tools" if getattr(state["messages"][-1], "tool_calls", None) else "writer"


def build_graph():
    g = StateGraph(TripState)
    g.add_node("research", research_node)
    g.add_node("tools", tools_node)
    g.add_node("writer", write_itinerary)
    g.add_edge(START, "research")
    g.add_conditional_edges("research", route, {"tools": "tools", "writer": "writer"})
    g.add_edge("tools", "research")
    g.add_edge("writer", END)
    return g.compile(checkpointer=MemorySaver())


def plan_trip(request: str, thread_id: str | None = None) -> dict:
    config = {"configurable": {"thread_id": thread_id or str(uuid.uuid4())}}
    return build_graph().invoke({"messages": [("user", request)]}, config=config)


if __name__ == "__main__":
    print(plan_trip("Weekend in Lisbon from Amsterdam", sys.argv[1] if len(sys.argv) > 1 else None)["itinerary"])
