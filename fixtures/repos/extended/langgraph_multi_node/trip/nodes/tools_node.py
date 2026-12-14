"""Run the tool calls from the last research message."""

from trip.tools import TOOLS

BY_NAME = {t.name: t for t in TOOLS}


def tools_node(state: dict) -> dict:
    last = state["messages"][-1]
    results = [BY_NAME[c["name"]].invoke(c["args"]) for c in getattr(last, "tool_calls", []) or []]
    return {"messages": [*state["messages"], ("tool", str(results))], "flights": results}
