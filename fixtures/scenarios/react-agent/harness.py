"""Scenario harness for langchain-ai/react-agent (runs with the target's own interpreter).

react-agent is a LangGraph app: ``telltale.init()`` turns on the LangChain instrumentor
(OpenInference), which captures the model calls and the search tool, and LangGraph's
``thread_id`` becomes the session. The search tool also gets ``@telltale.capture`` (below).
The graph runs unchanged with its own ``Context``; the model is the proxy's OpenAI alias
(``openai/<model>``).

Sandbox adapter (configuration, not a code change): the stock Tavily search tool is pointed at
the sandbox's mock search service, which speaks Tavily's API (``SEARCH_URL``).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import telltale

SCENARIO_DIR = Path(os.environ["TELLTALE_SCENARIO_DIR"])
RUN = json.loads(Path(os.environ["TELLTALE_SCENARIO_RUN"]).read_text())
os.environ.setdefault("TAVILY_API_KEY", "tvly-sandbox-not-a-key")

telltale.init(
    service="react-agent",
    manifest=SCENARIO_DIR / "telltale.yaml",
    session_from="langgraph.thread_id",
)

import langchain_tavily._utilities as tavily_api  # noqa: E402

tavily_api.TAVILY_API_URL = os.environ["SEARCH_URL"]  # mock search (Tavily-compatible)

from react_agent import graph  # noqa: E402
from react_agent.context import Context  # noqa: E402

# The scanner's patch for the one custom function here: ``@telltale.capture`` on the search
# tool (tools.py), so its result is captured as the manifest's tool inlet ``ep_5ff26e`` (the
# instrumentor's own tool span has no endpoint: LangChain starts it before ``search`` runs).
# A source-level decorator applies before ``TOOLS`` is built; at run time the equivalent is to
# decorate the coroutine the graph's ToolNode holds.
_search_tool = graph.nodes["tools"].bound.tools_by_name["search"]
_search_tool.coroutine = telltale.capture(endpoint="ep_5ff26e")(_search_tool.coroutine)


async def main() -> int:
    for run in RUN["runs"]:
        context = Context(model=f"openai/{RUN['model']}", max_search_results=3)
        result = await graph.ainvoke(
            {"messages": [("user", run["args"].get("task", RUN["task"]))]},
            config={"configurable": {"thread_id": run["session"]}, "recursion_limit": 25},
            context=context,
        )
        last = result["messages"][-1].content
        print(f"[{run['session']}] {len(result['messages'])} messages; answer: {last[:120]}")
    telltale.flush()
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
