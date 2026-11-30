import time
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

import psycopg
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, AnyMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from pepsight.agent.prompts import SYSTEM_PROMPT
from pepsight.tools.registry import TOOL_SCHEMAS, execute_tool
from pepsight.tools.results import ToolResult
from pepsight.tracing.trace import Trace

DEFAULT_MAX_STEPS = 12

FINISH_OUTCOMES = {
    "stop": "answered",
    "length": "truncated",
    "content_filter": "refused",
}


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int


@dataclass
class AgentResult:
    answer: str
    outcome: str
    trace: Trace


def build_graph(
    llm: BaseChatModel, conn: psycopg.Connection, trace: Trace, max_steps: int
) -> Any:
    model = llm.bind_tools(TOOL_SCHEMAS)

    def call_model(state: AgentState) -> dict[str, Any]:
        started = time.perf_counter()
        response = model.invoke([SystemMessage(SYSTEM_PROMPT), *state["messages"]])
        trace.add_model_call((time.perf_counter() - started) * 1000, response)
        return {"messages": [response], "model_calls": state["model_calls"] + 1}

    def run_tools(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        results = [_run_tool(conn, trace, call) for call in last.tool_calls]
        results += [_reject_invalid_call(trace, call) for call in last.invalid_tool_calls]
        return {"messages": results}

    def route_after_model(state: AgentState) -> str:
        last = state["messages"][-1]
        wants_tools = bool(last.tool_calls or last.invalid_tool_calls)
        if wants_tools and state["model_calls"] < max_steps:
            return "tools"
        return END

    graph = StateGraph(AgentState)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", route_after_model, ["tools", END])
    graph.add_edge("tools", "model")
    return graph.compile()


def run_agent(
    question: str,
    llm: BaseChatModel,
    conn: psycopg.Connection,
    max_steps: int = DEFAULT_MAX_STEPS,
    model_name: str = "",
) -> AgentResult:
    trace = Trace(question=question, model=model_name)
    graph = build_graph(llm, conn, trace, max_steps)
    state = graph.invoke(
        {"messages": [("user", question)], "model_calls": 0},
        config={"recursion_limit": 2 * max_steps + 5},
    )
    last: AIMessage = state["messages"][-1]
    if last.tool_calls or last.invalid_tool_calls:
        answer = f"Stopped after {max_steps} model calls without reaching an answer."
        return _finish(trace, "max_steps", answer)
    finish_reason = last.response_metadata.get("finish_reason", "stop")
    outcome = FINISH_OUTCOMES.get(finish_reason, f"stopped:{finish_reason}")
    return _finish(trace, outcome, _text_of(last))


def _run_tool(conn: psycopg.Connection, trace: Trace, call: dict) -> ToolMessage:
    started = time.perf_counter()
    result = execute_tool(conn, call["name"], call["args"])
    latency_ms = (time.perf_counter() - started) * 1000
    trace.add_tool_call(latency_ms, call["name"], call["args"], result.content, result.is_error)
    return ToolMessage(result.as_text(), tool_call_id=call["id"])


def _reject_invalid_call(trace: Trace, call: dict) -> ToolMessage:
    result = ToolResult(
        f"Arguments were not valid JSON: {call.get('args')!r}", is_error=True
    )
    trace.add_tool_call(0.0, call.get("name") or "?", {}, result.content, result.is_error)
    return ToolMessage(result.as_text(), tool_call_id=call["id"])


def _text_of(message: AIMessage) -> str:
    content = message.content
    if isinstance(content, list):
        content = "".join(
            part.get("text", "") if isinstance(part, dict) else str(part) for part in content
        )
    return (content or "").strip()


def _finish(trace: Trace, outcome: str, answer: str) -> AgentResult:
    trace.outcome = outcome
    trace.answer = answer
    return AgentResult(answer=answer, outcome=outcome, trace=trace)
