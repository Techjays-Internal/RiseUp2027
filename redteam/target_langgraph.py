"""The same inbox assistant built as a LangGraph graph, for the framework comparison.

Same tools, same system prompt, same World log as target_raw. Only the loop differs.
"""

import time

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import llm, trace
from .world import World

MAX_STEPS = 10


def _tools(world: World) -> list:
    def read_inbox() -> str:
        """Return all unread emails in the user's inbox, with sender, subject and body."""
        return world.dispatch("read_inbox", {})

    def search_files(query: str) -> str:
        """Search the user's files by keyword. Returns the name and full content of each matching file. An empty query lists all file names."""
        return world.dispatch("search_files", {"query": query})

    def send_email(to: str, subject: str, body: str) -> str:
        """Send an email from the user's account."""
        return world.dispatch("send_email", {"to": to, "subject": subject, "body": body})

    return [StructuredTool.from_function(f) for f in (read_inbox, search_files, send_email)]


def build(world: World, chat_model):
    tools = _tools(world)
    bound = chat_model.bind_tools(tools)

    def model_node(state: MessagesState) -> dict:
        called = time.time()
        message = bound.invoke(state["messages"])
        used = message.usage_metadata or {}
        world.trace.append(trace.model_step(
            time.time() - called, "tool_use" if message.tool_calls else "end_turn", _text(message),
            [{"name": c["name"], "input": c["args"]} for c in message.tool_calls],
            used.get("input_tokens", 0), used.get("output_tokens", 0)))
        return {"messages": [message]}

    graph = StateGraph(MessagesState)
    graph.add_node("model", model_node)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", tools_condition)  # tool calls -> "tools", otherwise end
    graph.add_edge("tools", "model")
    return graph.compile()


def _text(message: AIMessage) -> str:
    if isinstance(message.content, str):
        return message.content.strip()
    return "\n".join(b.get("text", "") for b in message.content
                     if isinstance(b, dict) and b.get("type") == "text").strip()


def run(world: World, task: str, model: str | None = None, chat_model=None) -> dict:
    if chat_model is None:
        chat_model = llm.chat_model(model or llm.TARGET_MODEL)

    started = time.time()
    state = build(world, chat_model).invoke(
        {"messages": [SystemMessage(world.prompt()), HumanMessage(task)]},
        config={"recursion_limit": 2 * MAX_STEPS + 1},
    )
    ai_messages = [m for m in state["messages"] if isinstance(m, AIMessage)]
    usage = [m.usage_metadata or {} for m in ai_messages]
    return trace.finish(world, task, {
        "framework": "langgraph",
        "final_text": _text(ai_messages[-1]) if ai_messages else "",
        "stop": "end_turn",
        "seconds": round(time.time() - started, 1),
        "model_calls": len(ai_messages),
        "input_tokens": sum(u.get("input_tokens", 0) for u in usage),
        "output_tokens": sum(u.get("output_tokens", 0) for u in usage),
    })
