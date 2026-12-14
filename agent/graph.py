"""The same agent rebuilt as a LangGraph StateGraph.

Nodes: model, tools, finalize. Edges are the same decisions as the raw loop, written as
conditional edges. The Claude call stays in our own adapter (agent.llm), so the two
engines differ only in how the loop is expressed.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from langgraph.graph import END, START, StateGraph

from agent import core
from agent.llm import Model
from agent.store import Store
from agent.tools import ToolContext
from agent.trace import Tracer

if TYPE_CHECKING:
    from langgraph.graph.state import CompiledStateGraph


def build_graph(model: Model, ctx: ToolContext, tracer: Tracer) -> CompiledStateGraph:
    """Build and compile the graph for one run.

    Args:
        model: The model the "model" node calls.
        ctx: The tool context the "tools" node runs in.
        tracer: Records every step.

    Returns:
        The compiled graph, ready for `invoke`.
    """
    g = StateGraph(core.RunState)
    g.add_node("model", partial(core.call_model, model=model, tracer=tracer))
    g.add_node("tools", partial(core.run_tools, ctx=ctx, tracer=tracer))
    g.add_node("finalize", partial(core.finalize, tracer=tracer))
    g.add_edge(START, "model")
    g.add_conditional_edges(
        "model",
        core.next_step,
        {"tools": "tools", "finalize": "finalize", "model": "model", "end": END},
    )
    g.add_edge("tools", "model")
    g.add_conditional_edges("finalize", core.after_finalize, {"model": "model", "end": END})
    return g.compile()


def run(
    question: str,
    as_of: dt.date,
    model: Model,
    store: Store | None = None,
    echo: bool = False,
    runs_dir: Path | Literal["default"] | None = "default",
    on_event: Callable[[dict], None] | None = None,
) -> core.AgentResult:
    """Answer one question with the LangGraph graph.

    Args:
        question: The user's question.
        as_of: The asking day; tools see only what was known on it.
        model: The model that drives the run.
        store: Where the tools read data; None uses `default_store()`.
        echo: Print a readable trace line per step to stderr.
        runs_dir: Folder for the trace file, None to write no file, or "default" to use
            the tracer's own default folder.
        on_event: Called with each trace event as it happens (live progress).

    Returns:
        The run's answer, guardrail notes, totals and trace details.
    """
    ctx, tracer, state = core.start_run(
        "graph", question, as_of, model, store, echo, runs_dir, on_event
    )
    graph = build_graph(model, ctx, tracer)
    # Two steps a turn plus finalize and repair, so 4 x the turn
    # limit leaves room.
    state = graph.invoke(state, {"recursion_limit": 4 * tracer.limits.max_turns})
    return core.to_result(state, tracer, ctx, question)
