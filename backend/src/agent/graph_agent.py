"""FundLens AI research agent built on LangGraph (selected on 2026-12-03).

Graph:
    START -> call_model --(tool calls)--> run_tools --(under limit)--> call_model
                  |                           |
                  +--(final / error)--> END   +--(limit reached)--> stop_at_limit -> END

- call_model: one Claude call through subAPI (services/llm_service.py, OpenAI SDK)
- run_tools:  every requested tool call is validated and executed by the ToolRegistry;
              results (or structured errors) are appended as `tool` messages
- stop_at_limit: ends the run when GRAPH_AGENT_MAX_MODEL_CALLS is reached

The model chooses tools; the graph never hardcodes a tool order. All numbers
(returns, comparisons) are computed in Python by the tools.
"""

import json
import time
from datetime import date
from importlib.metadata import version
from typing import Annotated, TypedDict
import operator

from langgraph.errors import GraphRecursionError
from langgraph.graph import END, START, StateGraph

from agent.agent_loop import AgentResult, _assistant_message
from agent.tracing import USAGE_UNAVAILABLE, ModelCallRecord, RunTrace, ToolCallRecord
from config import Settings, load_settings
from services.llm_service import LLMService, LLMServiceError
from tools.tool_registry import ToolRegistry, build_research_registry

RESEARCH_SYSTEM_PROMPT = """You are FundLens AI, a research assistant for Indian mutual funds and BSE-listed stocks.
Today's date is {today}.

Data rules:
- Use the tools for every fund or stock figure (scheme codes, NAVs, prices, dates, returns). Never invent or estimate data.
- Get scheme codes from search_mutual_funds; never guess a code. Fund names change: if a search finds nothing and the fund is likely renamed, you may try one current name; otherwise say it was not found.
- If a search returns several different funds that could match the user's words, list the main options and ask which one they mean; do not silently pick one. Different plans (Direct/Regular, Growth/IDCW) of the same fund are not ambiguous: report the Growth plan(s) and say which plan you used.
- Never calculate returns or other numbers yourself. Quote return_pct / cagr_pct and the exact start/end dates exactly as the tools computed them.
- For "last year", "last 3 years" etc. use the tool 'period' argument (1y, 3y, ...). For explicit dates use start_date/end_date (YYYY-MM-DD).
- To compare funds, call compare_mutual_funds once with all scheme codes. If 'ranges_differ' is true, explain the common date range that was used.
- For stocks use get_stock_history with BSE symbols (e.g. RELIANCE.BSE). Only about the last 100 trading days are available; say so if more was requested.
- If a tool returns an error, explain it plainly and do not guess.

Answer rules:
- When reporting a NAV or price, include its date and the source (MFapi.in or Alpha Vantage).
- Answer general concept questions directly, without tools.
- You cannot predict future prices or NAVs, give buy/sell recommendations, or provide real-time prices. If asked, say so and offer what you can do (historical data and calculated returns).
- Information only, not investment advice."""


class AgentState(TypedDict):
    messages: Annotated[list[dict], operator.add]  # reducer: node updates are appended
    model_calls: int
    status: str  # running | completed | empty_response | model_error | max_iterations_reached
    final_answer: str


def build_graph(llm: LLMService, registry: ToolRegistry, trace: RunTrace, max_model_calls: int):
    tool_definitions = registry.get_definitions()

    def call_model(state: AgentState) -> dict:
        iteration = state["model_calls"] + 1
        try:
            response = llm.chat(state["messages"], tool_definitions)
        except LLMServiceError as exc:
            trace.record_error(f"iteration {iteration}: model error: {exc}")
            return {"status": "model_error",
                    "final_answer": f"Sorry, the language model could not be reached: {exc}"}

        trace.record_model_call(ModelCallRecord(
            iteration=iteration,
            latency_ms=response.latency_ms,
            finish_reason=response.finish_reason,
            usage=response.usage if response.usage is not None else USAGE_UNAVAILABLE,
            requested_tools=[{"name": tc.name, "arguments": tc.arguments} for tc in response.tool_calls],
            content_preview=(response.content or "")[:200] or None,
        ))
        update = {"messages": [_assistant_message(response)], "model_calls": iteration}
        if not response.tool_calls:
            answer = (response.content or "").strip()
            if answer:
                update.update(status="completed", final_answer=answer)
            else:
                trace.record_error(f"iteration {iteration}: model returned an empty response")
                update.update(status="empty_response", final_answer="Sorry, the model returned an empty response.")
        return update

    def run_tools(state: AgentState) -> dict:
        iteration = state["model_calls"]
        tool_messages = []
        for tc in state["messages"][-1]["tool_calls"]:
            name = tc["function"]["name"]
            execution = registry.execute(name, tc["function"]["arguments"])
            trace.record_tool_call(ToolCallRecord(
                iteration=iteration,
                tool_call_id=tc["id"],
                name=name,
                arguments=execution.arguments,
                status="ok" if execution.ok else "error",
                result=execution.result,
                latency_ms=execution.latency_ms,
            ))
            if not execution.ok:
                error = execution.result.get("error", {})
                trace.record_error(f"iteration {iteration}: tool {name} failed: "
                                   f"{error.get('type')}: {error.get('message')}")
            tool_messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(execution.result, ensure_ascii=False),
            })
        return {"messages": tool_messages}

    def stop_at_limit(state: AgentState) -> dict:
        trace.record_error(f"maximum of {max_model_calls} model calls reached without a final answer")
        return {"status": "max_iterations_reached",
                "final_answer": f"Sorry, I could not complete this request within {max_model_calls} steps. "
                                "Please try a more specific question."}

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


def run_graph_agent(
    question: str,
    settings: Settings | None = None,
    llm=None,
    registry: ToolRegistry | None = None,
    max_model_calls: int | None = None,
    save_trace: bool = True,
    today: date | None = None,
) -> AgentResult:
    """Answer one question. Every run produces a trace (saved to TRACE_DIR unless save_trace=False)."""
    settings = settings or load_settings()
    llm = llm or LLMService(settings)
    registry = registry or build_research_registry(settings)
    max_model_calls = max_model_calls or settings.graph_agent_max_model_calls

    trace = RunTrace(question=question, model=settings.openai_model, agent="langgraph",
                     framework=f"langgraph {version('langgraph')}")
    app = build_graph(llm, registry, trace, max_model_calls)

    system_prompt = RESEARCH_SYSTEM_PROMPT.format(today=(today or date.today()).isoformat())
    state: dict = {
        "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": question}],
        "model_calls": 0,
        "status": "running",
        "final_answer": "",
    }
    started = time.perf_counter()
    try:
        # "updates" -> one event per executed node (trace steps); "values" -> full state after each step.
        for mode, chunk in app.stream(state, config={"recursion_limit": 2 * max_model_calls + 3},
                                      stream_mode=["updates", "values"]):
            if mode == "updates":
                for node in chunk:
                    trace.record_step(node, (time.perf_counter() - started) * 1000)
            else:
                state = chunk
        status, answer = state["status"], state["final_answer"]
    except GraphRecursionError as exc:  # backstop; the stop_at_limit node should end runs first
        trace.record_error(f"GraphRecursionError: {exc}")
        status, answer = "max_iterations_reached", "Sorry, the agent stopped because it exceeded its step limit."

    trace.wall_ms = round((time.perf_counter() - started) * 1000, 1)
    trace.finish(status, answer)
    if save_trace:
        trace.save(settings.trace_dir)
    return AgentResult(final_answer=answer, status=status, trace=trace, messages=state["messages"])
