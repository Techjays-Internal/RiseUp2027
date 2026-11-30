"""LangGraph spike: explicit StateGraph (agent node <-> ToolNode) with a step cap."""
import time
from typing import Annotated, TypedDict

from langchain_core.messages import AnyMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from common import QUESTION, SETTINGS, web_search_fn

MAX_STEPS = 4


@tool
def web_search(query: str, max_results: int = 5) -> str:
    """Search the public web. Returns titles, URLs and snippets."""
    return web_search_fn(query, max_results)


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    steps: int


llm = ChatOpenAI(base_url=SETTINGS.openai_base_url, api_key=SETTINGS.openai_api_key, model=SETTINGS.model,
                 max_retries=0, timeout=150).bind_tools([web_search])


def agent(state: State) -> dict:
    return {"messages": [llm.invoke(state["messages"])], "steps": state["steps"] + 1}


def route(state: State) -> str:
    last = state["messages"][-1]
    if getattr(last, "tool_calls", None) and state["steps"] < MAX_STEPS:
        return "tools"
    return END


g = StateGraph(State)
g.add_node("agent", agent)
g.add_node("tools", ToolNode([web_search]))
g.add_edge(START, "agent")
g.add_conditional_edges("agent", route, ["tools", END])
g.add_edge("tools", "agent")
app = g.compile()

t0 = time.perf_counter()
out = app.invoke({"messages": [SystemMessage("You are a research assistant."), HumanMessage(QUESTION)], "steps": 0})
dt = time.perf_counter() - t0
tok_in = sum((m.usage_metadata or {}).get("input_tokens", 0) for m in out["messages"] if hasattr(m, "usage_metadata"))
tok_out = sum((m.usage_metadata or {}).get("output_tokens", 0) for m in out["messages"] if hasattr(m, "usage_metadata"))
print("steps:", out["steps"], "| messages:", [type(m).__name__ for m in out["messages"]])
print(f"tokens in/out: {tok_in}/{tok_out} | wall: {dt:.1f}s")
print("final:", str(out["messages"][-1].content)[:800])
