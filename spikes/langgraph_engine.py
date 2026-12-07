"""Spike A: the agent loop rebuilt on LangGraph behind the AgentEngine interface. Kept for reference."""
import os
import time
from typing import Annotated, Any, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from standup_copilot.data.agents.prompts import system_prompt
from standup_copilot.data.mappers.openai_tools import to_openai_tools
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentOutcome
from standup_copilot.domain.usecases.submission_validator import SUBMIT_TOOL_NAME

MAX_SUBMIT_ATTEMPTS = 2
NUDGE = f"Call {SUBMIT_TOOL_NAME} with your result."


class State(TypedDict):
    messages: Annotated[list, add_messages]
    failed_submits: int
    extraction: Any
    error: str | None
    steps: int


def json_err(name: str) -> str:
    return f'{{"error": "{name}: arguments are not valid JSON"}}'


def _ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


class LangGraphEngine(AgentEngine):
    def __init__(self, base_url: str, api_key: str, model: str):
        # LangChain defaults that SubAPI may reject (temperature/n/stream_options) are
        # left at their ChatOpenAI defaults (None / unset) -- see report for what is sent.
        self._llm = ChatOpenAI(base_url=base_url, api_key=api_key, model=model,
                               max_retries=0, timeout=150)
        self._model = model

    def run(self, request, toolbox, validator, tracer) -> AgentOutcome:
        tools = to_openai_tools(toolbox, validator)
        llm = self._llm.bind_tools(tools)
        made = {"calls": 0}  # model calls actually made, readable even if the graph raises

        def agent(state: State) -> dict:
            start = time.monotonic()
            made["calls"] += 1
            trace_in = {"n_messages": len(state["messages"]),
                        "last_message": state["messages"][-1].content}
            try:
                reply: AIMessage = llm.invoke(state["messages"])
            except Exception as e:  # transport/model failure -> outcome, never raise
                detail = f"{type(e).__name__}: {e}"
                tracer.log("error", "model", trace_in, None, latency_ms=_ms(start), error=detail)
                return {"error": f"model unavailable: {detail}", "steps": state["steps"] + 1}
            usage = reply.usage_metadata or {}
            tracer.log("model", self._model, trace_in,
                       {"content": reply.content,
                        "tool_calls": [{"name": c["name"], "arguments": c["args"]}
                                       for c in reply.tool_calls]},
                       tokens_in=usage.get("input_tokens"), tokens_out=usage.get("output_tokens"),
                       latency_ms=_ms(start))
            update: dict = {"messages": [reply], "steps": state["steps"] + 1}
            if not (reply.tool_calls or reply.invalid_tool_calls):
                if update["steps"] >= request.max_steps:
                    update["error"] = "max_steps reached"
                update["messages"] = [reply, HumanMessage(NUDGE)]
            return update

        def run_tools(state: State) -> dict:
            last = state["messages"][-1]
            calls = last.tool_calls
            out: list = []
            failed = state["failed_submits"]
            # Malformed JSON args land in invalid_tool_calls: give feedback, count bad submits.
            for bad in last.invalid_tool_calls:
                out.append(ToolMessage(json_err(bad["name"]), tool_call_id=bad["id"]))
                tracer.log("tool" if bad["name"] != SUBMIT_TOOL_NAME else "submit",
                           bad["name"], bad["args"], "arguments are not valid JSON",
                           error="arguments are not valid JSON")
                if bad["name"] == SUBMIT_TOOL_NAME:
                    failed += 1
                    if failed >= MAX_SUBMIT_ATTEMPTS:
                        return {"messages": out, "failed_submits": failed,
                                "error": "submit validation failed: arguments are not valid JSON"}
            ordered = [c for c in calls if c["name"] != SUBMIT_TOOL_NAME] + [
                c for c in calls if c["name"] == SUBMIT_TOOL_NAME]
            for call in ordered:
                start = time.monotonic()
                if call["name"] != SUBMIT_TOOL_NAME:
                    result = toolbox.execute(call["name"], call["args"])
                    tracer.log("tool", call["name"], call["args"], result, latency_ms=_ms(start))
                    out.append(ToolMessage(result, tool_call_id=call["id"]))
                    continue
                extraction, errors = validator.validate(call["args"], request.transcript)
                tracer.log("submit", SUBMIT_TOOL_NAME, call["args"],
                           "ok" if extraction is not None else errors,
                           latency_ms=_ms(start), error="; ".join(errors) or None)
                if extraction is not None:
                    return {"messages": out, "extraction": extraction}
                failed += 1
                joined = "; ".join(errors)
                if failed >= MAX_SUBMIT_ATTEMPTS:
                    return {"messages": out, "failed_submits": failed,
                            "error": f"submit validation failed: {joined}"}
                out.append(ToolMessage(joined, tool_call_id=call["id"]))
            update: dict = {"messages": out, "failed_submits": failed}
            if state["steps"] >= request.max_steps:
                update["error"] = "max_steps reached"
            return update

        def after_agent(state: State) -> str:
            if state["error"]:
                return END
            last = state["messages"][-1]
            return "tools" if last.type == "ai" and (last.tool_calls or last.invalid_tool_calls) else "agent"

        def after_tools(state: State) -> str:
            return END if state["extraction"] is not None or state["error"] else "agent"

        g = StateGraph(State)
        g.add_node("agent", agent)
        g.add_node("tools", run_tools)
        g.set_entry_point("agent")
        g.add_conditional_edges("agent", after_agent, {"tools": "tools", "agent": "agent", END: END})
        g.add_conditional_edges("tools", after_tools, {"agent": "agent", END: END})
        app = g.compile()

        init: State = {
            "messages": [
                SystemMessage(system_prompt("native", tools)),
                HumanMessage(f"Meeting date: {request.meeting_date.isoformat()}"
                             f"\n\nTranscript:\n{request.transcript}"),
            ],
            "failed_submits": 0, "extraction": None, "error": None, "steps": 0,
        }
        try:  # recursion_limit is only a safety net; max_steps is enforced in the nodes
            final = app.invoke(init, {"recursion_limit": 4 * request.max_steps + 4})
        except GraphRecursionError:
            return AgentOutcome(None, made["calls"], "max_steps reached")
        except Exception as e:
            return AgentOutcome(None, made["calls"], f"graph error: {type(e).__name__}: {e}")
        return AgentOutcome(final["extraction"], final["steps"], final["error"])


def from_env(model: str | None = None) -> LangGraphEngine:
    return LangGraphEngine(os.environ["OPENAI_BASE_URL"], os.environ["OPENAI_API_KEY"],
                           model or os.environ.get("OPENAI_MODEL", "claude"))
