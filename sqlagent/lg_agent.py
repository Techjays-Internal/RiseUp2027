"""Framework trial A: the same agent as an explicit LangGraph state machine.

    START -> agent --(tool calls)--> tools -> agent ...
                   --(submit_answer)--> finish -> END

Usage:  python -m sqlagent.lg_agent "your question"
"""

from __future__ import annotations

import json
import sys
import time
from typing import Annotated, Literal, TypedDict

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langchain_openai import ChatOpenAI
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from .common import (GET_SCHEMA_DOC, RUN_SQL_DOC, SAMPLE_VALUES_DOC, SUBMIT_DOC, SYSTEM_PROMPT, QueryLog, finish,
                     step_limit_result, tool_get_schema, tool_run_sql, tool_sample_values)
from .config import settings
from .trace import Trace


class SubmitAnswer(BaseModel):
    status: Literal["answered", "needs_clarification", "cannot_answer", "refused"]
    answer: str
    sql: str | None = Field(None, description="The exact SQL that produced the answer (answered only).")


PROMPT = SYSTEM_PROMPT + """
Before filtering on a text value the user mentions (a category, rating, country, name...), call
sample_values to see how it is actually stored.

Earlier turns of this conversation may come before the latest question. Use them to read
follow-ups ("which film?", "now by store", "only 2022") as continuing the earlier question,
for example as the answer to a clarifying question you asked. Always query the database again.
"""

MAX_HISTORY_TURNS = 6


def history_messages(history: list[dict] | None) -> list[AnyMessage]:
    """Earlier turns as plain chat messages: each question and the final answer (with its SQL).
    Tool calls from earlier turns are left out, which keeps the context small."""
    msgs: list[AnyMessage] = []
    for turn in (history or [])[-MAX_HISTORY_TURNS:]:
        reply = f"[{turn.get('status', 'answered')}] {turn.get('answer', '')}"
        if turn.get("sql"):
            reply += f"\nSQL used: {turn['sql']}"
        msgs += [HumanMessage(turn["question"]), AIMessage(reply)]
    return msgs


class State(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    result: dict | None


def build(model: str, log: QueryLog):
    @tool(description=GET_SCHEMA_DOC)
    def get_schema() -> str:
        return tool_get_schema()

    @tool(description=RUN_SQL_DOC)
    def run_sql(sql: str) -> str:
        return tool_run_sql(sql, log)

    @tool(description=SAMPLE_VALUES_DOC)
    def sample_values(table: str, column: str, limit: int = 20) -> str:
        return tool_sample_values(table, column, limit)

    @tool("submit_answer", args_schema=SubmitAnswer, description=SUBMIT_DOC)
    def submit_answer(status: str, answer: str, sql: str | None = None) -> str:
        return "Submitted."

    llm = ChatOpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key, model=model,
                     max_retries=0, timeout=150)
    llm_with_tools = llm.bind_tools([get_schema, run_sql, sample_values, submit_answer], tool_choice="required")

    def agent(state: State) -> dict:
        return {"messages": [llm_with_tools.invoke(state["messages"])]}

    def finish_node(state: State) -> dict:
        call = next(c for c in state["messages"][-1].tool_calls if c["name"] == "submit_answer")
        a = call["args"]
        return {"result": finish(a.get("status"), a.get("answer"), a.get("sql"), log),
                "messages": [ToolMessage("Submitted.", tool_call_id=call["id"])]}

    def route(state: State) -> str:
        last = state["messages"][-1]
        calls = getattr(last, "tool_calls", None) or []
        if any(c["name"] == "submit_answer" for c in calls):
            return "finish"
        return "tools" if calls else "agent"

    g = StateGraph(State)
    g.add_node("agent", agent)
    g.add_node("tools", ToolNode([get_schema, run_sql, sample_values], handle_tool_errors=True))
    g.add_node("finish", finish_node)
    g.add_edge(START, "agent")
    g.add_conditional_edges("agent", route, {"tools": "tools", "finish": "finish", "agent": "agent"})
    g.add_edge("tools", "agent")
    g.add_edge("finish", END)
    return g.compile()


def ask(question: str, model: str | None = None, on_event=None, history: list[dict] | None = None) -> dict:
    """history: earlier turns of the conversation, oldest first, each {question, status, answer, sql}."""
    model = model or settings.llm_model
    log, trace = QueryLog(), Trace(question=question, model=model, on_event=on_event)
    graph = build(model, log)
    state = {"messages": [SystemMessage(PROMPT), *history_messages(history), HumanMessage(question)], "result": None}
    if history:
        trace.note(0, f"conversation history: {min(len(history), MAX_HISTORY_TURNS)} earlier turn(s)")
    result, step, t0, call_args = None, 0, time.perf_counter(), {}
    try:
        # Each agent turn is two graph steps (agent + tools), plus one for finish.
        for update in graph.stream(state, {"recursion_limit": settings.max_steps * 2 + 1}, stream_mode="updates"):
            ms = int((time.perf_counter() - t0) * 1000)
            for node, delta in update.items():
                if node == "agent":
                    step += 1
                    m: AIMessage = delta["messages"][-1]
                    u = m.usage_metadata or {}
                    call_args.update({c["id"]: c["args"] for c in m.tool_calls})
                    trace.model_call(step, ms, u.get("input_tokens", 0), u.get("output_tokens", 0),
                                     {"text": m.content or None,
                                      "tool_calls": [{"name": c["name"], "arguments": json.dumps(c["args"])}
                                                     for c in m.tool_calls]})
                elif node == "tools":
                    for tm in delta["messages"]:
                        content = str(tm.content)
                        summary = {"ok": not content.startswith("ERROR"), "chars": len(content)}
                        if content.startswith("ERROR"):
                            summary["error"] = content[:200]
                        trace.tool_call(step, tm.name, call_args.get(tm.tool_call_id, {}), ms, summary)
                elif node == "finish":
                    result = delta["result"]
                    trace.tool_call(step, "submit_answer", {}, 0, {"status": result["status"]})
            t0 = time.perf_counter()
    except Exception as e:  # GraphRecursionError: step limit hit
        if type(e).__name__ != "GraphRecursionError":
            raise
        trace.note(step, "step limit reached")
    result = result or step_limit_result()
    result["usage"] = trace.summary()
    result["trace_file"] = trace.save(result)
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('usage: python -m sqlagent.lg_agent "your question"')
    out = ask(" ".join(sys.argv[1:]))
    print(json.dumps({k: v for k, v in out.items() if k != "rows"} | {"rows": out["rows"][:10]}, indent=2, default=str))
