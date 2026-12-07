"""Framework spike: LangGraph StateGraph + checkpointer + interrupt() through subAPI (Chat Completions only).

Run: uv run --extra spikes python spikes/spike_langgraph.py
Luna suggests, the geometry code checks: every tool runs through luna.tools.call, so submit_options re-verifies.
"""
import json
import sys
import time

from langchain_core.messages import HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, MessagesState, StateGraph
from langgraph.types import Command, interrupt

from luna import tools as luna_tools
from luna.config import SYSTEM_PROMPT, settings
from luna.trace import Tracer, new_run_id

REQUEST, SCENE = "Fix clash C1", "S01"
cfg = settings()
session = luna_tools.Session.for_scene(SCENE)
tracer = Tracer(new_run_id(SCENE, "spike-langgraph"), SCENE, "spike-langgraph", REQUEST, cfg.model)
llm = ChatOpenAI(base_url=cfg.base_url, api_key=cfg.api_key, model=cfg.model, max_retries=0, timeout=150)
llm = llm.bind_tools(luna_tools.schemas(["inspect_clash", "try_fix", "submit_options"]))


class State(MessagesState):
    steps: int


def agent(state: State) -> dict:
    step = state["steps"] + 1
    t0 = time.perf_counter()
    msg = llm.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
    usage = msg.usage_metadata or {}  # per-step tokens come straight off the AIMessage
    tracer.model_call(step, int((time.perf_counter() - t0) * 1000), usage.get("input_tokens"),
                      usage.get("output_tokens"), [c["name"] for c in msg.tool_calls], str(msg.content))
    return {"messages": [msg], "steps": step}


def run_tools(state: State) -> dict:
    calls = state["messages"][-1].tool_calls
    # Human gate BEFORE any side effect: on resume LangGraph re-runs this whole node from the top.
    if any(c["name"] == "submit_options" for c in calls):
        answer = interrupt({"confirm": "submit_options", "args": next(c["args"] for c in calls if c["name"] == "submit_options")})
        if answer != "yes":
            return {"messages": [ToolMessage(json.dumps({"error": "coordinator declined"}), tool_call_id=c["id"]) for c in calls]}
    out = []
    for c in calls:
        t0 = time.perf_counter()
        result = luna_tools.call(session, c["name"], c["args"])
        tracer.tool_call(state["steps"], c["name"], c["args"], result, int((time.perf_counter() - t0) * 1000))
        out.append(ToolMessage(json.dumps(result), tool_call_id=c["id"]))
    return {"messages": out}


def after_agent(state: State) -> str:
    if not state["messages"][-1].tool_calls or state["steps"] >= cfg.max_steps:
        return END
    return "tools"


graph = StateGraph(State)
graph.add_node("agent", agent)
graph.add_node("tools", run_tools)
graph.add_edge(START, "agent")
graph.add_conditional_edges("agent", after_agent, ["tools", END])
graph.add_conditional_edges("tools", lambda s: END if session.done else "agent", ["agent", END])
app = graph.compile(checkpointer=InMemorySaver())

if __name__ == "__main__":
    thread = {"configurable": {"thread_id": tracer.run_id}, "recursion_limit": 4 * cfg.max_steps}
    t0, inp = time.perf_counter(), {"messages": [HumanMessage(REQUEST)], "steps": 0}
    while True:
        app.invoke(inp, thread)
        snap = app.get_state(thread)  # checkpointed state: messages, steps, pending interrupts
        if not snap.interrupts:
            break
        print("  ⏸ interrupt:", json.dumps(snap.interrupts[0].value)[:200])
        answer = input("  confirm submit? [yes/no] ") if sys.stdin.isatty() else "yes"
        inp = Command(resume=answer.strip())
    steps = app.get_state(thread).values["steps"]
    reason = "submitted" if session.done else ("max_steps" if steps >= cfg.max_steps else "no_submission")
    tracer.end((session.submission or {}).get("verdict"), reason, steps)
    print("wall_s", round(time.perf_counter() - t0, 1), "checkpoints", len(list(app.get_state_history(thread))))
    print("submission", json.dumps(session.submission, indent=1))
