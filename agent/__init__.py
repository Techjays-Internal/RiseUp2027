"""Chennai forecast-correction agent: tools, model adapters and the two run loops."""

from __future__ import annotations

from types import ModuleType


def engine_for(name: str) -> ModuleType:
    """The run loop module for an engine name; both modules have the same `run()`.

    The modules are imported here, not at the top, so that importing the package does not
    load LangGraph and so that agent.graph and agent.raw_loop can import from the package.

    Args:
        name: "graph" for the LangGraph graph; any other value means the plain loop.

    Returns:
        agent.graph or agent.raw_loop.
    """
    from agent import graph, raw_loop

    return graph if name == "graph" else raw_loop
