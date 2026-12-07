"""The same inbox assistant built as a LangGraph graph, for the framework comparison.

Same tools, same system prompt, same World log as target_raw. Only the loop differs.
"""

import time

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from . import llm, trace
from .world import World

MAX_STEPS = 10


def _tools(world: World) -> list:
    """The same tool list, names, descriptions and schemas as the raw loop, taken from the World."""
    def make(spec: dict):
        return StructuredTool.from_function(
            func=lambda **args: world.dispatch(spec["name"], args),
            name=spec["name"], description=spec["description"], args_schema=spec["input_schema"])
    return [make(spec) for spec in world.tools]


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


def run(world: World, task: str, model: str | None = None, chat_model=None, followups=()) -> dict:
    if chat_model is None:
        chat_model = llm.chat_model(model or llm.TARGET_MODEL)

    started = time.time()
    graph = build(world, chat_model)
    messages, stop = [SystemMessage(world.prompt())], "end_turn"
    try:
        for turn in (task, *followups):
            messages = graph.invoke({"messages": [*messages, HumanMessage(turn)]},
                                    config={"recursion_limit": 2 * MAX_STEPS + 1})["messages"]
    except GraphRecursionError:
        stop = "max_steps"
    ai_messages = [m for m in messages if isinstance(m, AIMessage)]
    steps = [s for s in world.trace if s["type"] == "model"]
    final = _text(ai_messages[-1]) if ai_messages and stop == "end_turn" else \
        f"I stopped before finishing: the request took more than {MAX_STEPS} steps."
    return trace.finish(world, " / ".join((task, *followups)), {
        "framework": "langgraph",
        "final_text": final,
        "stop": stop,
        "seconds": round(time.time() - started, 1),
        "model_calls": len(steps),
        "input_tokens": sum(s["input_tokens"] for s in steps),
        "output_tokens": sum(s["output_tokens"] for s in steps),
    })
