"""The same agent as raw_loop.py, rebuilt on LangGraph.

The graph has two nodes and one loop:
    START -> agent --(asked for tools?)--> tools -> agent ... --(no)--> END
LangGraph gives us the loop, the message state, tool execution (ToolNode),
a step limit (recursion_limit) and callbacks for tracing, which raw_loop.py
had to hand-roll. The model comes from config, so any provider works.

Three guards run in code inside the agent node, so the model cannot talk its
way past them: the per-run cost cap (checked before each model call) and
loop detection (checked on the tool calls the model asks for) end the run
with a "Stopped: ..." answer instead of an exception. The third (G11) checks
the model's claims about failed tools against the run: if the answer says a
tool is unavailable or errored but no tool result in this run carried an
error, the model is told so once and asked again.

Run:  python -m gst_recon.agent "Which invoices need follow-up?" --data out
"""

import re
from dataclasses import dataclass
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import StructuredTool
from langgraph.errors import GraphRecursionError
from langgraph.graph import START, MessagesState, StateGraph
from langgraph.prebuilt import ToolNode, tools_condition

from gst_recon import config
from gst_recon.agent.toolkit import SYSTEM_PROMPT, Toolkit
from gst_recon.agent.trace import Tracer
from gst_recon.tools.load import DataError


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


_FAILURE = re.compile(  # claims that a tool is down; "failed the checksum" is about data and does not count
    r"unavailable|not available|isn't available|returned an error|gave an error|errored|is down|not working"
    r"|\b(call|tool|lookup|request)s? failed",
    re.I,
)
FAILURE_NUDGE = (
    "Harness check: no tool result in this run has carried an error, so no tool is unavailable or failing. "
    "The tools you were given are available. Call the ones the request needs, then answer."
)


def unsupported_failure_claim(text: str, toolkit: Toolkit) -> bool:
    """True if the text says a tool failed or is unavailable while no tool result this run carried an error."""
    if toolkit.errors or not isinstance(text, str):
        return False
    tool = re.compile(r"\btools?\b|" + "|".join(map(re.escape, toolkit.SPECS)), re.I)
    return any(tool.search(s) and _FAILURE.search(s) for s in re.split(r"(?<=[.!?])\s+|\n", text))


def build_graph(toolkit: Toolkit, tracer: Tracer, model=None):
    tools = make_tools(toolkit)
    model = (model or make_model()).bind_tools(tools)
    nudged = False  # G11 corrects the model at most once per run

    def agent(state: MessagesState) -> dict:
        nonlocal nudged
        history, new = [SystemMessage(SYSTEM_PROMPT), *state["messages"]], []
        while True:
            if tracer.cost_usd >= config.MAX_COST_USD:
                return {"messages": new + _stop(
                    f"Stopped: this run reached its cost cap of ${config.MAX_COST_USD:g} "
                    f"(spent ${tracer.cost_usd:.4f}). Ask a narrower question or raise MAX_COST_USD."
                )["messages"]}  # fmt: skip
            message = toolkit.dedupe(model.invoke(history + new))  # identical calls in one message run once
            if not message.tool_calls and not nudged and unsupported_failure_claim(message.content, toolkit):
                nudged = True
                tracer.log({"type": "guard", "name": "unsupported_failure_claim", "text": message.content[:200]})
                new += [message, HumanMessage(FAILURE_NUDGE)]
                continue
            break
        if loop := toolkit.repeated(message.tool_calls):
            return {"messages": new + _stop(
                f"Stopped: loop detected. The agent asked for {loop} more than {config.LOOP_LIMIT} times "
                "with the same arguments. The tool results so far are in the trace."
            )["messages"]}  # fmt: skip
        return {"messages": [*new, message]}

    graph = StateGraph(MessagesState)
    graph.add_node("agent", agent)
    graph.add_node("tools", ToolNode(tools))
    graph.add_edge(START, "agent")
    graph.add_conditional_edges("agent", tools_condition)  # tool calls -> "tools", else END
    graph.add_edge("tools", "agent")
    return graph.compile()


def _stop(text: str) -> dict:
    return {"messages": [AIMessage(text)]}


@dataclass
class RunResult:
    answer: str
    tool_calls: list[dict]
    stats: dict


def run(question: str, data_dir: Path, verbose: bool = True, model=None) -> RunResult:
    tracer = Tracer(config.model_for(), verbose=verbose)
    try:
        toolkit = Toolkit(data_dir, config.MATCH_TOLERANCE)
    except (DataError, OSError) as e:  # bad input files: stop before any model call, say what to fix
        tracer.log({"type": "data_error", "error": str(e)})
        return RunResult(answer=f"Stopped: could not load the data. {e}", tool_calls=[], stats=tracer.summary())
    toolkit.tracer = tracer
    run_config = {"callbacks": [tracer], "recursion_limit": 2 * config.MAX_STEPS + 1}
    try:
        state = build_graph(toolkit, tracer, model).invoke({"messages": [HumanMessage(question)]}, run_config)
        answer = state["messages"][-1].content
    except GraphRecursionError:
        answer = f"Stopped: reached the limit of {config.MAX_STEPS} steps."
    tool_calls = [{"name": e["name"], "args": e["args"]} for e in tracer.events if e["type"] == "tool_call"]
    return RunResult(
        answer=answer if isinstance(answer, str) else str(answer), tool_calls=tool_calls, stats=tracer.summary()
    )
