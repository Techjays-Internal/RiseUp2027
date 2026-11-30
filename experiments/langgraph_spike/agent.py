"""Standalone LangGraph spike: StateGraph + the plain OpenAI SDK. No langchain* imports.

LangGraph provides the orchestration (state, reducers, nodes, conditional edges,
recursion limit, streaming of node updates). It does NOT provide a model client,
tool schemas, argument validation or tool execution, so those are reused from
Tuesday's code (LLMService = OpenAI SDK wrapper, ToolRegistry = validation).

Graph:
    START -> call_model --(tool calls)--> run_tools --(under limit)--> call_model
                  |                           |
                  +--(final / error)--> END   +--(limit reached)--> stop_at_limit -> END
"""

import json
import operator
import time
from typing import Annotated, TypedDict

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from common import QUESTION, SYSTEM_PROMPT, Settings, SpikeTrace, load_settings
from agent.agent_loop import _assistant_message  # Tuesday helper: LLMResponse -> OpenAI assistant message
from services.llm_service import LLMService, LLMServiceError
from tools.tool_registry import ToolRegistry, build_default_registry


class AgentState(TypedDict):
    messages: Annotated[list[dict], operator.add]  # reducer: node updates are appended
    model_calls: int
    status: str  # running | completed | empty_response | model_error | max_iterations_reached
    final_answer: str


def build_graph(llm: LLMService, registry: ToolRegistry, trace: SpikeTrace, max_model_calls: int):
    tool_definitions = registry.get_definitions()

    def call_model(state: AgentState) -> dict:
        try:
            response = llm.chat(state["messages"], tool_definitions)
        except LLMServiceError as exc:
            trace.errors.append(f"model error: {exc}")
            return {"status": "model_error", "final_answer": f"Model call failed: {exc}"}

        trace.model_call(response.latency_ms, response.usage, [tc.name for tc in response.tool_calls],
                         finish_reason=response.finish_reason)
        update = {"messages": [_assistant_message(response)], "model_calls": state["model_calls"] + 1}
        if not response.tool_calls:
            answer = (response.content or "").strip()
            update["status"] = "completed" if answer else "empty_response"
            update["final_answer"] = answer or "The model returned an empty response."
        return update

    def run_tools(state: AgentState) -> dict:
        tool_messages = []
        for tc in state["messages"][-1]["tool_calls"]:
            execution = registry.execute(tc["function"]["name"], tc["function"]["arguments"])
            trace.tool_call(execution.name, execution.arguments, execution.result, execution.latency_ms)
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(execution.result, ensure_ascii=False),
            })
        return {"messages": tool_messages}

    def stop_at_limit(state: AgentState) -> dict:
        return {
            "status": "max_iterations_reached",
            "final_answer": f"Stopped after {max_model_calls} model calls without a final answer.",
        }

    def route_after_model(state: AgentState) -> str:
        return "run_tools" if state["status"] == "running" else END

    def route_after_tools(state: AgentState) -> str:
        return "stop_at_limit" if state["model_calls"] >= max_model_calls else "call_model"

    graph = StateGraph(AgentState)
    graph.add_node("call_model", call_model)
    graph.add_node("run_tools", run_tools)
    graph.add_node("stop_at_limit", stop_at_limit)
    graph.add_edge(START, "call_model")
    graph.add_conditional_edges("call_model", route_after_model, ["run_tools", END])
    graph.add_conditional_edges("run_tools", route_after_tools, ["call_model", "stop_at_limit"])
    graph.add_edge("stop_at_limit", END)
    return graph.compile()


def run(question: str = QUESTION, max_model_calls: int = 5, settings: Settings | None = None) -> SpikeTrace:
    settings = settings or load_settings()
    trace = SpikeTrace("langgraph", question, settings.openai_model)
    app = build_graph(LLMService(settings), build_default_registry(settings), trace, max_model_calls)

    initial: AgentState = {
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": question}],
        "model_calls": 0,
        "status": "running",
        "final_answer": "",
    }
    final_state: dict = dict(initial)
    node_path = []
    t0 = time.perf_counter()
    try:
        # "updates" gives one event per node run (used as the execution path);
        # "values" gives the full state after each step (last one = final state).
        for mode, chunk in app.stream(initial, config={"recursion_limit": 2 * max_model_calls + 3},
                                      stream_mode=["updates", "values"]):
            if mode == "updates":
                for node in chunk:
                    node_path.append(f"{node}@{(time.perf_counter() - t0) * 1000:.0f}ms")
            else:
                final_state = chunk
    except GraphRecursionError as exc:
        trace.errors.append(f"GraphRecursionError: {exc}")
        return trace.finish("recursion_limit", None)

    trace.notes.append("node path: " + " -> ".join(node_path))
    return trace.finish(final_state["status"], final_state["final_answer"])


def invoke_tool_layer(name: str, args: dict, settings: Settings | None = None) -> str:
    """LangGraph has no tool layer; the run_tools node uses Tuesday's ToolRegistry."""
    execution = build_default_registry(settings or load_settings()).execute(name, json.dumps(args))
    return f"returned to model: {json.dumps(execution.result, ensure_ascii=False)}"
