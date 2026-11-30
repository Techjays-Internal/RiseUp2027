"""InboxGuard - LangGraph version (the chosen framework, see DECISIONS.md).

Graph:   START -> agent --(tool_calls)--> tools -> agent ...
                       +--(final / step limit)--> END

Usage:
    python -m agent.graph "VM-SBIKYC" "Your KYC expires today, update at bit.ly/x"
"""

import json
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from agent.core import MAX_STEPS, SYSTEM, Trace, execute_tools, first_prompt, parse_reply
from agent.llm import complete


class State(TypedDict):
    transcript: list[str]      # conversation so far, sent to the model each step
    pending_calls: list        # tool calls requested by the last model reply
    final: dict | None         # final decision once the model gives one
    model_calls: int
    trace: Trace


def agent_node(state: State) -> dict:
    reply, meta = complete(SYSTEM, "\n\n".join(state["transcript"]))
    out, error = parse_reply(reply)
    state["trace"].add("model_call", reply=reply, **meta)
    update = {"model_calls": state["model_calls"] + 1, "pending_calls": []}
    if error:
        update["transcript"] = state["transcript"] + [error]
    elif "final" in out:
        update["final"] = out["final"]
    else:
        update["transcript"] = state["transcript"] + [reply]
        update["pending_calls"] = out["tool_calls"]
    return update


def tools_node(state: State) -> dict:
    feedback = execute_tools(state["pending_calls"], state["trace"])
    return {"transcript": state["transcript"] + [feedback], "pending_calls": []}


def route(state: State) -> str:
    if state["final"] is not None or state["model_calls"] >= MAX_STEPS:
        return END
    return "tools" if state["pending_calls"] else "agent"


builder = StateGraph(State)
builder.add_node("agent", agent_node)
builder.add_node("tools", tools_node)
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route, {"tools": "tools", "agent": "agent", END: END})
builder.add_edge("tools", "agent")
GRAPH = builder.compile()


def run(sender: str, text: str, run_id: str | None = None, live: bool = False) -> dict:
    trace = Trace("graph", sender, text, live=live)
    state = GRAPH.invoke({"transcript": [first_prompt(sender, text)], "pending_calls": [],
                          "final": None, "model_calls": 0, "trace": trace})
    final = state["final"] or {"type": "IGNORE", "action": "NONE", "confidence": "LOW",
                               "reasons": ["stopped: max steps reached"], "error": "max_steps"}
    return trace.finish(final, run_id)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('usage: python -m agent.graph "<sender>" "<message text>"')
    print(f"\nMESSAGE from {sys.argv[1]}:\n  {sys.argv[2]}\n\nTRACE (LangGraph: agent <-> tools)")
    result = run(sys.argv[1], sys.argv[2], live=True)
    print("\nDECISION")
    print(json.dumps(result["final"], indent=2, ensure_ascii=False))
    print(f"\ntotals: {result['totals']}\ntrace:  {result['trace_file']}")
