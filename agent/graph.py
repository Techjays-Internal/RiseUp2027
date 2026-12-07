"""InboxGuard - LangGraph version (the chosen framework, see DECISIONS.md).

Graph:   START -> agent --(tool_calls)--> tools --(no writes)--> agent ...
                       |                       +--(add_reminder)--> confirm (pauses, asks the user) -> agent
                       +--(final / step limit / cost limit / model down)--> END

The confirm node uses LangGraph's interrupt(): the run pauses, the caller asks the user, and the graph
resumes from the checkpoint with the answer. Nothing is written without a yes.

Usage:
    python -m agent.graph "VM-AIRBIL" "Your Airtel bill of Rs.899 is due on 15-Dec-2026. Pay at airtel.in"
"""

import json
import sys
import uuid
from typing import Callable, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from agent.core import (MAX_MESSAGE_CHARS, MAX_STEPS, SYSTEM, Trace, execute_tools, fallback, first_prompt,
                        precheck_links,
                        over_budget, parse_reply)
from agent.llm import LLMError, complete
from agent.tools import run_tool


class State(TypedDict):
    transcript: list[str]      # conversation so far, sent to the model each step
    pending_calls: list        # tool calls requested by the last model reply
    pending_writes: list       # add_reminder calls waiting for the user's confirmation
    final: dict | None         # final decision once the model gives one
    model_calls: int


# The trace is not part of the checkpointed state (it is a live object); nodes find it by thread id.
_TRACES: dict[str, Trace] = {}


def _trace(config) -> Trace:
    return _TRACES[config["configurable"]["thread_id"]]


def agent_node(state: State, config) -> dict:
    trace = _trace(config)
    spent = over_budget(trace)
    if spent:  # budget guard: stop cleanly before another paid call
        trace.add("harness", event="cost_limit", detail=spent)
        return {"final": fallback(f"Stopped: {spent}.", "cost_limit"), "pending_calls": []}
    try:
        reply, meta = complete(SYSTEM, "\n\n".join(state["transcript"]))
    except LLMError as exc:  # retries exhausted: stop cleanly instead of crashing
        trace.add("harness", event="model_unavailable", detail=str(exc)[:200])
        return {"final": fallback("Could not finish the check: the AI model was unavailable.", "model_unavailable"),
                "model_calls": state["model_calls"] + 1, "pending_calls": []}
    out, error = parse_reply(reply)
    trace.add("model_call", reply=reply, **meta)
    update = {"model_calls": state["model_calls"] + 1, "pending_calls": []}
    if error:
        update["transcript"] = state["transcript"] + [error]
    elif "final" in out:
        update["final"] = out["final"]
    else:
        update["transcript"] = state["transcript"] + [reply]
        update["pending_calls"] = out["tool_calls"]
    return update


def tools_node(state: State, config) -> dict:
    held: list = []
    feedback = execute_tools(state["pending_calls"], _trace(config), held=held)
    return {"transcript": state["transcript"] + [feedback], "pending_calls": [], "pending_writes": held}


def confirm_node(state: State, config) -> dict:
    """Pause and ask the user before any write. On resume, interrupt() returns the answers."""
    trace = _trace(config)
    # Re-check the guardrails at write time, before asking (defence in depth: nothing a held write
    # was queued before may have changed the verdict).
    blocked = ("a link in this message is suspicious" if trace.saw_suspicious_link() else
               "a safety check failed, so this message could not be verified" if trace.saw_unavailable_check()
               else None)
    if blocked:
        for args in state["pending_writes"]:
            trace.add("tool_call", tool="add_reminder", args=args, latency_s=0.0,
                      result={"ok": False, "error": f"blocked by guardrail at write time: {blocked}"})
        feedback = (f"USER CONFIRMATION\nNot asked: blocked by guardrail ({blocked}). Nothing was saved. "
                    "Do not call add_reminder again. Give your final answer.")
        return {"transcript": state["transcript"] + [feedback], "pending_writes": []}
    answers = interrupt({"action": "add_reminder", "reminders": state["pending_writes"]})
    by = answers.get("by", "user") if isinstance(answers, dict) else "user"
    approvals = answers.get("approved", []) if isinstance(answers, dict) else answers
    outcome = []
    for i, args in enumerate(state["pending_writes"]):
        ok = bool(approvals[i]) if i < len(approvals) else False  # no answer means no
        trace.add("confirmation", reminder=args, approved=ok, by=by)
        if ok:
            result = run_tool("add_reminder", args)
            trace.add("tool_call", tool="add_reminder", args=args, result=result, latency_s=0.0)
            outcome.append({"reminder": args, "user": "approved", "result": result})
        else:
            outcome.append({"reminder": args, "user": "declined", "result": "not saved"})
    feedback = ("USER CONFIRMATION\n" + json.dumps(outcome, ensure_ascii=False)
                + "\nDo not call add_reminder again. Give your final answer.")
    return {"transcript": state["transcript"] + [feedback], "pending_writes": []}


def route_after_agent(state: State) -> str:
    if state["final"] is not None or state["model_calls"] >= MAX_STEPS:
        return END
    return "tools" if state["pending_calls"] else "agent"


def route_after_tools(state: State) -> str:
    return "confirm" if state["pending_writes"] else "agent"


builder = StateGraph(State)
builder.add_node("agent", agent_node)
builder.add_node("tools", tools_node)
builder.add_node("confirm", confirm_node)
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", route_after_agent, {"tools": "tools", "agent": "agent", END: END})
builder.add_conditional_edges("tools", route_after_tools, {"confirm": "confirm", "agent": "agent"})
builder.add_edge("confirm", "agent")
GRAPH = builder.compile(checkpointer=InMemorySaver())


def ask_user(request: dict) -> dict:
    """Default approver: ask in the terminal. Anything but y/yes is a no."""
    approved = []
    for r in request["reminders"]:
        amount = f"Rs.{r['amount']:,}" if r.get("amount") is not None else "no amount"
        answer = input(f"\n  >> Save reminder '{r['title']}' ({amount}, due {r.get('due_date') or 'soon'})? [y/N] ")
        approved.append(answer.strip().lower() in ("y", "yes"))
    return {"approved": approved, "by": "user"}


def approve_all(request: dict) -> dict:
    """For automated evals only: approves every write and says so in the trace."""
    return {"approved": [True] * len(request["reminders"]), "by": "eval-auto-approve"}


def decline_all(request: dict) -> dict:
    return {"approved": [False] * len(request["reminders"]), "by": "eval-auto-decline"}


def run(sender: str, text: str, run_id: str | None = None, live: bool = False,
        approve: Callable[[dict], dict] = ask_user) -> dict:
    thread = uuid.uuid4().hex
    trace = Trace("graph", sender, text, live=live)
    if len(text) > MAX_MESSAGE_CHARS:
        trace.add("harness", event="message_truncated",
                  detail=f"{len(text)} chars cut to {MAX_MESSAGE_CHARS}; every link in the full text checked")
        precheck_links(text, trace)
    _TRACES[thread] = trace
    config = {"configurable": {"thread_id": thread}, "recursion_limit": 4 * MAX_STEPS + 10}
    try:
        GRAPH.invoke({"transcript": [first_prompt(sender, text)], "pending_calls": [], "pending_writes": [],
                      "final": None, "model_calls": 0}, config)
        snapshot = GRAPH.get_state(config)
        while snapshot.interrupts:  # paused at confirm: ask, then resume from the checkpoint
            GRAPH.invoke(Command(resume=approve(snapshot.interrupts[0].value)), config)
            snapshot = GRAPH.get_state(config)
    finally:
        _TRACES.pop(thread, None)
    state = snapshot.values
    if state["final"] is None:
        trace.add("harness", event="step_limit", detail=f"stopped after {MAX_STEPS} model calls")
    final = state["final"] or fallback(f"Stopped after {MAX_STEPS} AI steps without a decision.", "max_steps")
    return trace.finish(final, run_id)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('usage: python -m agent.graph "<sender>" "<message text>"')
    print(f"\nMESSAGE from {sys.argv[1]}:\n  {sys.argv[2]}\n\nTRACE (LangGraph: agent <-> tools -> confirm)")
    result = run(sys.argv[1], sys.argv[2], live=True)
    print("\nDECISION")
    print(json.dumps(result["final"], indent=2, ensure_ascii=False))
    print(f"\ntotals: {result['totals']}\ntrace:  {result['trace_file']}")
