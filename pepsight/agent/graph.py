import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Annotated, Any, TypedDict

import openai
from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelRateLimitError,
    ModelTimeoutError,
)
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from pepsight.agent.prompts import SYSTEM_PROMPT
from pepsight.harness.context import prepare_context
from pepsight.harness.memory import new_thread_id
from pepsight.harness.retry import call_with_retries
from pepsight.tools.registry import enabled_tool_schemas, execute_tool
from pepsight.tools.results import ToolResult
from pepsight.tracing.cost import max_cost_from_env
from pepsight.tracing.trace import Trace

DEFAULT_MAX_STEPS = 12
MODEL_ATTEMPTS = 3
MAX_REPEATS = 1
TRANSIENT_MODEL_ERRORS = (
    openai.APIConnectionError,
    openai.RateLimitError,
    openai.InternalServerError,
    ModelConnectionError,
    ModelTimeoutError,
    ModelRateLimitError,
    ModelAPIError,
)

FINISH_OUTCOMES = {
    "stop": "answered",
    "length": "truncated",
    "content_filter": "refused",
}

REPEAT_WARNING = (
    "Not run: you already made this exact call in this run (same tool, same "
    "arguments). Use the earlier result or change your approach. Repeating a call "
    "again will end the run."
)


class AgentState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]
    model_calls: int
    model_error: str
    stop_reason: str
    seen_calls: list[str]
    repeats: int


@dataclass
class AgentResult:
    answer: str
    outcome: str
    trace: Trace


@dataclass(frozen=True)
class Limits:
    max_steps: int = DEFAULT_MAX_STEPS
    max_cost_usd: float = field(default_factory=max_cost_from_env)


def build_graph(
    llm: BaseChatModel,
    conn: Any,
    trace: Trace,
    limits: Limits,
    sleep: Callable[[float], None] = time.sleep,
    checkpointer: BaseCheckpointSaver | None = None,
) -> Any:
    model = llm.bind_tools(enabled_tool_schemas())

    def call_model(state: AgentState) -> dict[str, Any]:
        context = prepare_context(state["messages"])
        retries = []
        started = time.perf_counter()
        try:
            response = call_with_retries(
                lambda: model.invoke([SystemMessage(SYSTEM_PROMPT), *context.messages]),
                retry_on=TRANSIENT_MODEL_ERRORS,
                attempts=MODEL_ATTEMPTS,
                on_retry=lambda attempt, error: retries.append(attempt),
                sleep=sleep,
            )
        except TRANSIENT_MODEL_ERRORS as error:
            trace.add_model_error((time.perf_counter() - started) * 1000, error, len(retries))
            return {"model_error": f"{type(error).__name__}: {error}"}
        latency_ms = (time.perf_counter() - started) * 1000
        trace.add_model_call(latency_ms, response, len(retries), context.trimmed)
        model_calls = state["model_calls"] + 1
        update = {"messages": [response], "model_calls": model_calls}
        if response.tool_calls or response.invalid_tool_calls:
            update["stop_reason"] = _limit_reached(model_calls, trace, limits)
        return update

    def run_tools(state: AgentState) -> dict[str, Any]:
        last = state["messages"][-1]
        seen = list(state["seen_calls"])
        repeats = state["repeats"]
        results = []
        for call in last.tool_calls:
            key = _call_key(call)
            if key in seen:
                repeats += 1
                results.append(_refuse_repeat(trace, call))
                continue
            seen.append(key)
            results.append(_run_tool(conn, trace, call))
        results += [_reject_invalid_call(trace, call) for call in last.invalid_tool_calls]
        update = {"messages": results, "seen_calls": seen, "repeats": repeats}
        if repeats > MAX_REPEATS:
            update["stop_reason"] = "looped"
        return update

    def stop_or(next_node: str) -> Callable[[AgentState], str]:
        def route(state: AgentState) -> str:
            if state.get("model_error") or state.get("stop_reason"):
                return END
            if next_node == "tools":
                last = state["messages"][-1]
                if not (last.tool_calls or last.invalid_tool_calls):
                    return END
            return next_node

        return route

    graph = StateGraph(AgentState)
    graph.add_node("model", call_model)
    graph.add_node("tools", run_tools)
    graph.add_edge(START, "model")
    graph.add_conditional_edges("model", stop_or("tools"), ["tools", END])
    graph.add_conditional_edges("tools", stop_or("model"), ["model", END])
    return graph.compile(checkpointer=checkpointer)


def _limit_reached(model_calls: int, trace: Trace, limits: Limits) -> str:
    if model_calls >= limits.max_steps:
        return "max_steps"
    if trace.totals["cost_usd"] >= limits.max_cost_usd:
        return "budget"
    return ""


def run_agent(
    question: str,
    llm: BaseChatModel,
    conn: Any,
    max_steps: int = DEFAULT_MAX_STEPS,
    model_name: str = "",
    sleep: Callable[[float], None] = time.sleep,
    *,
    max_cost_usd: float | None = None,
    checkpointer: BaseCheckpointSaver | None = None,
    thread_id: str = "",
) -> AgentResult:
    limits = Limits(max_steps, max_cost_from_env() if max_cost_usd is None else max_cost_usd)
    if checkpointer is not None:
        thread_id = thread_id or new_thread_id()
    trace = Trace(question=question, model=model_name, thread_id=thread_id)
    graph = build_graph(llm, conn, trace, limits, sleep, checkpointer)
    config: dict[str, Any] = {"recursion_limit": 2 * max_steps + 5}
    if checkpointer is not None:
        config["configurable"] = {"thread_id": thread_id}
    state = graph.invoke(
        {
            "messages": [HumanMessage(question)],
            "model_calls": 0,
            "model_error": "",
            "stop_reason": "",
            "seen_calls": [],
            "repeats": 0,
        },
        config=config,
    )
    return _result(state, trace, limits)


def _result(state: dict[str, Any], trace: Trace, limits: Limits) -> AgentResult:
    if state.get("model_error"):
        answer = (
            f"The model could not be reached after {MODEL_ATTEMPTS} attempts "
            f"({state['model_error']}). No answer was produced."
        )
        return _finish(trace, "model_error", answer)
    stop_reason = state.get("stop_reason")
    if stop_reason:
        return _finish(trace, stop_reason, _stop_message(stop_reason, trace, limits))
    last: AIMessage = state["messages"][-1]
    finish_reason = last.response_metadata.get("finish_reason", "stop")
    outcome = FINISH_OUTCOMES.get(finish_reason, f"stopped:{finish_reason}")
    return _finish(trace, outcome, _text_of(last))


def _stop_message(stop_reason: str, trace: Trace, limits: Limits) -> str:
    if stop_reason == "max_steps":
        return f"Stopped after {limits.max_steps} model calls without reaching an answer."
    if stop_reason == "budget":
        return (
            f"Stopped: this run reached its cost cap of ${limits.max_cost_usd:.2f} "
            f"(spent about ${trace.totals['cost_usd']:.2f}) before reaching an answer."
        )
    return (
        "Stopped: the agent kept repeating the same tool call after a warning, so the "
        "run was ended to avoid a loop. No answer was produced."
    )


def _call_key(call: dict) -> str:
    return f"{call['name']}:{json.dumps(call['args'], sort_keys=True, default=str)}"


def _refuse_repeat(trace: Trace, call: dict) -> ToolMessage:
    trace.add_tool_call(0.0, call["name"], call["args"], REPEAT_WARNING, True, repeated=True)
    result = ToolResult(REPEAT_WARNING, is_error=True)
    return ToolMessage(result.as_text(), tool_call_id=call["id"])


def _run_tool(conn: Any, trace: Trace, call: dict) -> ToolMessage:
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
    return _real_line_breaks((content or "").strip())


def _real_line_breaks(text: str) -> str:
    if "\n" not in text and "\\n" in text:
        return text.replace("\\n", "\n")
    return text


def _finish(trace: Trace, outcome: str, answer: str) -> AgentResult:
    trace.outcome = outcome
    trace.answer = answer
    return AgentResult(answer=answer, outcome=outcome, trace=trace)
