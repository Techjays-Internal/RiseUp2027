"""The same agent on LangGraph, for the framework comparison in DECISIONS.md.

Same prompt, tools, argument validation and trace format as tracker/agent.py; only the loop differs:
a two-node graph (model -> tools -> model) instead of a for loop.
Usage: python -m tracker.graph_agent [--reset] data/meetings/2026-11-03-kickoff.md ...
"""
import json
import os
import sys
import time
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, MessagesState, StateGraph

from tracker import tools
from tracker.agent import EFFORT, MAX_STEPS, MODEL, SYSTEM, TOOLS, TRACES, call_tool, user_prompt


def run(meeting_path: str) -> dict:
    meeting = Path(meeting_path)
    llm = ChatOpenAI(model=MODEL, base_url=os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                     api_key=os.environ.get("OPENAI_API_KEY", "local-dev"), max_retries=0, timeout=450,
                     reasoning_effort=EFFORT).bind_tools(TOOLS)
    TRACES.mkdir(exist_ok=True)
    trace_path = TRACES / f"{time.strftime('%Y%m%d-%H%M%S')}-{meeting.stem}.jsonl"
    totals = {"input_tokens": 0, "output_tokens": 0, "latency_ms": 0, "steps": 0}

    with trace_path.open("w") as trace:
        def log(event: dict):
            trace.write(json.dumps(event) + "\n")
            print(json.dumps(event)[:200])

        def model(state: MessagesState):
            t0 = time.perf_counter()
            msg = llm.invoke(state["messages"])
            ms = round((time.perf_counter() - t0) * 1000)
            usage = msg.usage_metadata or {}
            totals["steps"] += 1
            totals["input_tokens"] += usage.get("input_tokens", 0)
            totals["output_tokens"] += usage.get("output_tokens", 0)
            totals["latency_ms"] += ms
            log({"event": "model_call", "engine": "langgraph", "step": totals["steps"], "model": MODEL,
                 "finish_reason": msg.response_metadata.get("finish_reason"),
                 "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"), "latency_ms": ms})
            return {"messages": [msg]}

        def act(state: MessagesState):
            out = []
            for tc in state["messages"][-1].tool_calls:
                t0 = time.perf_counter()
                # LangChain has already parsed the arguments; our validation still runs inside call_tool
                result, is_error = call_tool(tc["name"], json.dumps(tc["args"]))
                log({"event": "tool_call", "step": totals["steps"], "name": tc["name"], "input": json.dumps(tc["args"]),
                     "result": result, "is_error": is_error, "latency_ms": round((time.perf_counter() - t0) * 1000)})
                out.append(ToolMessage(result, tool_call_id=tc["id"]))
            return {"messages": out}

        graph = StateGraph(MessagesState)
        graph.add_node("model", model)
        graph.add_node("tools", act)
        graph.add_edge(START, "model")
        graph.add_conditional_edges("model", lambda s: "tools" if s["messages"][-1].tool_calls else END)
        graph.add_edge("tools", "model")
        app = graph.compile()

        try:
            final = app.invoke({"messages": [SystemMessage(SYSTEM), HumanMessage(user_prompt(meeting))]},
                               {"recursion_limit": 2 * MAX_STEPS})  # each step is two graph nodes
        except GraphRecursionError:
            log({"event": "stopped", "reason": f"max_steps={MAX_STEPS}", **totals})
            return {"summary": None, "trace": str(trace_path), **totals}
        text = final["messages"][-1].content
        log({"event": "final", "text": text, **totals})
    return {"summary": text, "trace": str(trace_path), **totals}


if __name__ == "__main__":
    if "--reset" in sys.argv:
        tools.STATE.unlink(missing_ok=True)
    for path in [a for a in sys.argv[1:] if not a.startswith("--")]:
        print(json.dumps(run(path), indent=2))
