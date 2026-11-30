"""The same agent as raw_loop.py, rebuilt on LangGraph.

The graph has two nodes and one loop:
    START -> agent --(asked for tools?)--> tools -> agent ... --(no)--> END
LangGraph gives us the loop, the message state, tool execution (ToolNode),
a step limit (recursion_limit) and callbacks for tracing, which raw_loop.py
had to hand-roll. The model comes from config, so any provider works.

Run:  python -m gst_recon.agent "Which invoices need follow-up?" --data out
"""

from dataclasses import dataclass
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from gst_recon import config
from gst_recon.agent.toolkit import SYSTEM_PROMPT, Toolkit
from gst_recon.agent.trace import Tracer


def make_model(role: str | None = None):
    """The single place a chat model is created. Provider and model come from .env."""
    return init_chat_model(
        config.model_for(role), base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=180, max_retries=2
    )


def make_tools(toolkit: Toolkit) -> list[StructuredTool]:
    return [
        StructuredTool.from_function(
            func=lambda _n=name, **kw: toolkit.call(_n, kw), name=name, description=desc, args_schema=schema
        )
        for name, (schema, desc) in toolkit.SPECS.items()
    ]


def build_graph(toolkit: Toolkit):
    tools = make_tools(toolkit)
    model = make_model().bind_tools(tools)

    def agent(state: MessagesState) -> dict:
        return {"messages": [model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)  # tool calls -> "tools", else END
    graph.add_edge("tools", "agent")
    return graph.compile()


@dataclass
class RunResult:
    answer: str
    tool_calls: list[dict]
    stats: dict


def run(question: str, data_dir: Path, verbose: bool = True) -> RunResult:
    toolkit = Toolkit(data_dir, config.MATCH_TOLERANCE)
    tracer = Tracer(verbose=verbose)
    run_config = {"callbacks": [tracer], "recursion_limit": 2 * config.MAX_STEPS + 1}
    try:
        state = build_graph(toolkit).invoke({"messages": [HumanMessage(question)]}, run_config)
        answer = state["messages"][-1].content
    except GraphRecursionError:
        answer = f"Stopped: reached the limit of {config.MAX_STEPS} steps."
    tool_calls = [{"name": e["name"], "args": e["args"]} for e in tracer.events if e["type"] == "tool_call"]
    return RunResult(
        answer=answer if isinstance(answer, str) else str(answer), tool_calls=tool_calls, stats=tracer.summary()
    )
