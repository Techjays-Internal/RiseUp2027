"""Engine 2: the same agent as a LangGraph state graph.

        START -> decide -> act -> (report accepted or cap hit?) -> END
                    ^        |
                    +--------+   otherwise loop back

decide = one model call that must pick a tool
act    = run the tool on the desk and append the result

Two optional extras, both off by default and both proven by evals/check_resume.py:
  checkpointer    saves the state after every step, so a run can continue after a restart
  approve_finish  stops before a report is submitted and waits for a person's answer
"""
from __future__ import annotations

import json
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from . import llm
from .desk import TOOLS
from . import prompts

# Room for 5 searches + 6 reads + 3 finish attempts + a few rejected calls.
MAX_STEPS = 18


class State(TypedDict):
    messages: Annotated[list, operator.add]
    pending: list
    steps: int
    stop: str


def restore(desk, messages: list) -> int:
    """The checkpoint holds the conversation, not the desk. After a restart the desk is empty, so
    replay every tool call the desk already answered. Calls a reviewer turned down never reached
    the desk and are skipped. Returns the number of calls replayed."""
    answered = {m["tool_call_id"]: json.loads(m["content"]) for m in messages if m.get("role") == "tool"}
    n = 0
    for m in messages:
        for tc in m.get("tool_calls") or []:
            if tc["id"] in answered and answered[tc["id"]].get("judge"):
                desk.judge_sent_back = 1      # the judge's one send-back was used before the restart
                continue
            if tc["id"] in answered and not answered[tc["id"]].get("reviewer"):
                desk.call(tc["function"]["name"], json.loads(tc["function"].get("arguments") or "{}"))
                n += 1
    return n


def build(desk, tracer, max_steps: int = MAX_STEPS, checkpointer=None, approve_finish: bool = False):
    def decide(state: State) -> dict:
        try:
            r = llm.chat(state["messages"], tools=TOOLS, tool_choice="required")
        except llm.LLMError as e:
            tracer.log("error", "model", str(e))
            return {"pending": [], "stop": f"model error: {e}", "steps": state["steps"] + 1}
        tracer.log("model", "decide", {"tool_calls": [c["name"] for c in r["tool_calls"]],
                                       "args": [c["args"] for c in r["tool_calls"]]}, r["usage"], r["latency_ms"])
        if not r["tool_calls"]:
            return {"messages": [{"role": "assistant", "content": r["content"] or ""},
                                 {"role": "user", "content": "Reply with a tool call."}],
                    "pending": [], "steps": state["steps"] + 1}
        return {"messages": [r["message"]], "pending": r["tool_calls"], "steps": state["steps"] + 1}

    def act(state: State) -> dict:
        if approve_finish and any(tc["name"] == "finish" for tc in state["pending"]):
            # The run stops here. It continues when someone answers, in this process or a later one.
            answer = interrupt({"waiting_for": "approval of the report", "report": state["pending"][0]["args"]})
            tracer.log("guard", "approval", answer)
            if answer != "approve":
                no = {"accepted": False, "reviewer": True, "errors": [f"a reviewer turned the report down: {answer}"]}
                return {"messages": [{"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(no)}
                                     for tc in state["pending"]], "pending": []}
        out = []
        for tc in state["pending"]:
            result = desk.call(tc["name"], tc["args"])
            tracer.log("tool", tc["name"], result)
            out.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, ensure_ascii=False)})
        return {"messages": out, "pending": []}

    def route(state: State) -> str:
        if desk.finished or state.get("stop") or state["steps"] >= max_steps:
            return "end"
        return "decide"

    g = StateGraph(State)
    g.add_node("decide", decide)
    g.add_node("act", act)
    g.add_edge(START, "decide")
    g.add_edge("decide", "act")
    g.add_conditional_edges("act", route, {"decide": "decide", "end": END})
    return g.compile(checkpointer=checkpointer)


def run(desk, tracer, max_steps: int = MAX_STEPS) -> None:
    app = build(desk, tracer, max_steps)
    init = {"messages": [{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": prompts.user(desk.topic)}],
            "pending": [], "steps": 0, "stop": ""}
    final = app.invoke(init, config={"recursion_limit": 4 * max_steps + 10})
    if not desk.finished:
        reason = final.get("stop") or f"max steps ({max_steps}) reached"
        desk.force_stop(reason)
        tracer.log("guard", "stop", reason)
