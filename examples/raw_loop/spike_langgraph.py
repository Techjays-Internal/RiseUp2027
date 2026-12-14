"""Spike (W01-T02, time-boxed): the raw loop's naming task as a LangGraph StateGraph.

Same tools, same models and the same trace records as ``raw_loop.py``; only the loop changes:
state is a typed dict with reducers, the loop is two nodes and a conditional edge, max steps
is LangGraph's ``recursion_limit``, and a SQLite/memory checkpointer gives resume for free.

    uv run python examples/raw_loop/spike_langgraph.py [--script name|loop|typo] [--max-steps N]
"""

from __future__ import annotations

import argparse
import json
import operator
import sys
import time
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

sys.path.insert(0, str(Path(__file__).resolve().parent))
import raw_loop  # noqa: E402  (the tools and models under test are shared)


class NamingState(TypedDict):
    history: Annotated[list[dict[str, Any]], operator.add]  # reducer: nodes append
    reply: dict[str, Any]
    step: int


def build(repo: Path, path: str, agent: str, model, trace):
    tool_state: dict[str, Any] = {"repo": repo, "agent": agent, "endpoints": [], "names": {}}

    def model_node(s: NamingState) -> dict[str, Any]:
        t0 = time.monotonic()
        reply, usage = model(f"Name every endpoint in {path}.", s["history"], agent)
        ms = round((time.monotonic() - t0) * 1000, 1)
        step = s["step"] + 1
        trace({"step": step, "type": "model_call", "reply": reply, "latency_ms": ms, **usage})
        return {"reply": reply, "step": step}

    def tool_node(s: NamingState) -> dict[str, Any]:
        reply = s["reply"]
        t0 = time.monotonic()
        result = raw_loop.run_tool(
            tool_state, str(reply.get("tool")), dict(reply.get("args") or {})
        )
        ms = round((time.monotonic() - t0) * 1000, 1)
        call = {"tool": reply.get("tool"), "args": reply.get("args")}
        trace({"step": s["step"], "type": "tool_call", **call, "result": result, "latency_ms": ms})
        return {"history": [{"call": reply, "result": result}]}

    def route(s: NamingState) -> str:
        return END if s["history"][-1]["result"].get("done") else "model"

    g = StateGraph(NamingState)
    g.add_node("model", model_node)
    g.add_node("tool", tool_node)
    g.add_edge(START, "model")
    g.add_edge("model", "tool")
    g.add_conditional_edges("tool", route, {"model": "model", END: END})
    return g.compile(checkpointer=InMemorySaver())


def run(repo: Path, path: str, agent: str, model, max_steps: int, trace) -> dict[str, Any]:
    graph = build(repo, path, agent, model, trace)
    # one step = 2 node runs (model, tool); recursion_limit counts node runs
    config = {"configurable": {"thread_id": "spike"}, "recursion_limit": 2 * max_steps}
    try:
        final = graph.invoke({"history": [], "reply": {}, "step": 0}, config)
    except GraphRecursionError:
        trace({"step": max_steps, "type": "stop", "reason": "max_steps"})
        return {"status": "max_steps", "steps": max_steps}
    trace({"step": final["step"], "type": "stop", "reason": "done"})
    return {
        "status": "done",
        "steps": final["step"],
        "names": final["history"][-1]["result"]["names"],
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--repo", type=Path, default=Path("fixtures/repos/shell_agent"))
    p.add_argument("--file", default="devbot/tools.py")
    p.add_argument("--script", default="name", choices=["name", "loop", "typo"])
    p.add_argument("--max-steps", type=int, default=8)
    a = p.parse_args(argv)
    agent = a.repo.resolve().name.replace("_", "-")
    model = raw_loop.scripted_model(a.file, a.script)
    out = run(
        a.repo,
        a.file,
        agent,
        model,
        a.max_steps,
        lambda r: print(json.dumps(r, ensure_ascii=False)),
    )
    print(json.dumps(out, ensure_ascii=False), file=sys.stderr)
    return 0 if out["status"] == "done" else 1


if __name__ == "__main__":
    sys.exit(main())
