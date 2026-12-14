"""Research node: GPT decides which flights to look up."""

import os

from langchain_openai import ChatOpenAI

from trip.tools import TOOLS

SYSTEM = "You research trips. Use find_flights before recommending a flight."


def research_node(state: dict) -> dict:
    llm = ChatOpenAI(model=os.environ.get("TRIP_RESEARCH_MODEL", "gpt-4o-mini")).bind_tools(TOOLS)
    reply = llm.invoke([("system", SYSTEM), *state["messages"]])
    return {"messages": [*state["messages"], reply]}
