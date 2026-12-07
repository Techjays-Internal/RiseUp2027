"""The agent loop as a LangGraph graph: an ``agent`` node (one model call) and a
``tools`` node (tools, then submit), held to the same contract as RawLoopEngine."""
import json
import time
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
    convert_to_openai_messages,
)
from langgraph.errors import GraphRecursionError
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from standup_copilot.data.agents.retry import with_backoff
from standup_copilot.data.agents.model_errors import model_failure
from standup_copilot.data.agents.prompts import system_prompt
from standup_copilot.data.mappers.openai_tools import to_openai_tools
from standup_copilot.domain.rules.loop_guard import RepeatGuard
from standup_copilot.domain.rules.budget import budget_error
from standup_copilot.domain.entities.extraction import Extraction
from standup_copilot.domain.repositories.agent_engine import (
    AgentEngine,
    AgentOutcome,
    AgentRequest,
)
from standup_copilot.domain.repositories.tracer import Tracer
from standup_copilot.domain.usecases.submission_validator import (
    SUBMIT_TOOL_NAME,
    SubmissionValidator,
)
from standup_copilot.domain.usecases.toolbox import Toolbox

NUDGE = f"Call {SUBMIT_TOOL_NAME} with your result."
MAX_SUBMIT_ATTEMPTS = 2
NOT_JSON = "arguments are not valid JSON"


@dataclass(frozen=True)
class _Action:
    id: str
    name: str
    args: dict | None  # None when the arguments were not a JSON object
    raw_args: Any


class _State(TypedDict):
    messages: Annotated[list[BaseMessage], add_messages]
    failed_submits: int
    extraction: Extraction | None
    error: str | None
    steps: int
    pending: list[_Action]  # the last reply's calls, for the tools node


def _ms_since(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


def _actions(reply: AIMessage) -> list[_Action]:
    """Valid calls (non-object args count as invalid), then invalid ones."""
    valid = [_Action(c["id"] or "", c["name"], c["args"] if isinstance(c["args"], dict) else None,
                     c["args"]) for c in reply.tool_calls]
    invalid = [_Action(c["id"] or "", c["name"] or "", None, c["args"])
               for c in reply.invalid_tool_calls]
    return valid + invalid


def _sanitised(reply: AIMessage, actions: list[_Action]) -> AIMessage:
    """A fresh assistant message to keep in state: valid calls unchanged, invalid
    ones as ``{}`` (strict gateways 400 on echoed invalid JSON); no provider extras."""
    if not actions:
        return AIMessage(content=reply.content if isinstance(reply.content, str) else "")
    return AIMessage(content="", tool_calls=[
        {"id": a.id, "name": a.name, "args": a.args if a.args is not None else {}}
        for a in actions])


class LangGraphEngine(AgentEngine):
    def __init__(self, chat_model: BaseChatModel, model: str,
                 max_cost_usd: float | None = None) -> None:
        self._chat_model = chat_model
        self._model = model
        self._max_cost_usd = max_cost_usd

    def run(
        self,
        request: AgentRequest,
        toolbox: Toolbox,
        validator: SubmissionValidator,
        tracer: Tracer,
    ) -> AgentOutcome:
        made = {"calls": 0}  # model calls made; readable even if the graph raises
        try:
            tools = to_openai_tools(toolbox, validator)
            app = self._graph(tools, request, toolbox, validator, tracer, made)
            init: _State = {
                "messages": [
                    SystemMessage(system_prompt("native", tools)),
                    HumanMessage(f"Meeting date: {request.meeting_date.isoformat()}"
                                 f"\n\nTranscript:\n{request.transcript}"),
                ],
                "failed_submits": 0, "extraction": None, "error": None, "steps": 0,
                "pending": [],
            }
            # recursion_limit is only a safety net; max_steps is enforced in the nodes.
            final = app.invoke(init, {"recursion_limit": 4 * request.max_steps + 4})
        except GraphRecursionError:
            return AgentOutcome(None, made["calls"], "max_steps reached")
        except Exception as e:  # never raise: any failure becomes an outcome
            return AgentOutcome(None, made["calls"], f"graph error: {type(e).__name__}: {e}")
        return AgentOutcome(final["extraction"], made["calls"], final["error"])

    def _graph(self, tools: list[dict], request: AgentRequest, toolbox: Toolbox,
               validator: SubmissionValidator, tracer: Tracer, made: dict) -> Any:
        """Compile the two-node graph; ``made["calls"]`` counts model calls."""
        llm = self._chat_model.bind_tools(tools)
        guard = RepeatGuard()  # one per run: the graph is compiled per run()

        def agent(state: _State) -> dict:
            made["calls"] += 1
            steps = state["steps"] + 1
            last = state["messages"][-1]
            trace_in = {"n_messages": len(state["messages"]),
                        "last_message": convert_to_openai_messages(last)}
            start = time.monotonic()
            try:
                reply = with_backoff(lambda: llm.invoke(state["messages"]), tracer, trace_in)
                if not isinstance(reply, AIMessage):
                    raise TypeError(f"reply is {type(reply).__name__}, not AIMessage")
            except Exception as e:  # transport or malformed reply -> outcome, never raise
                detail = f"{type(e).__name__}: {e}"
                tracer.log("error", "model", trace_in, None,
                           latency_ms=_ms_since(start), error=detail)
                return {"error": model_failure(e, detail), "steps": steps}
            usage = reply.usage_metadata or {}
            tracer.log(
                "model", self._model, trace_in,
                {"content": reply.content,
                 "tool_calls": [{"name": c["name"], "arguments": c["args"]}
                                for c in reply.tool_calls]
                 + [{"name": c["name"], "arguments": c["args"]}
                    for c in reply.invalid_tool_calls]},
                tokens_in=usage.get("input_tokens"), tokens_out=usage.get("output_tokens"),
                latency_ms=_ms_since(start),
            )
            over = budget_error(tracer.summary(), self._max_cost_usd)
            if over:
                return {"error": over, "steps": steps, "pending": []}
            actions = _actions(reply)
            update: dict = {"messages": [_sanitised(reply, actions)], "steps": steps,
                            "pending": actions}
            if not actions:
                update["messages"].append(HumanMessage(NUDGE))
                if steps >= request.max_steps:
                    update["error"] = "max_steps reached"
            return update

        def run_tools(state: _State) -> dict:
            out: list[ToolMessage] = []
            failed = state["failed_submits"]
            # Ordinary tools first (in order), then any submits.
            ordered = [a for a in state["pending"] if a.name != SUBMIT_TOOL_NAME] + [
                a for a in state["pending"] if a.name == SUBMIT_TOOL_NAME]
            for action in ordered:
                if action.name != SUBMIT_TOOL_NAME:
                    out.append(ToolMessage(self._run_tool(action, toolbox, tracer, guard),
                                           tool_call_id=action.id))
                    continue
                extraction, errors = self._submit(action, validator, request, tracer)
                if extraction is not None:
                    return {"messages": out, "extraction": extraction}
                failed += 1
                joined = "; ".join(errors)
                if failed >= MAX_SUBMIT_ATTEMPTS:
                    return {"messages": out, "failed_submits": failed,
                            "error": f"submit validation failed: {joined}"}
                out.append(ToolMessage(joined, tool_call_id=action.id))
            update: dict = {"messages": out, "failed_submits": failed}
            if state["steps"] >= request.max_steps:
                update["error"] = "max_steps reached"
            return update

        def after_agent(state: _State) -> str:
            if state["error"]:
                return END
            return "tools" if state["pending"] else "agent"

        def after_tools(state: _State) -> str:
            return END if state["extraction"] is not None or state["error"] else "agent"

        g = StateGraph(_State)
        g.add_node("agent", agent)
        g.add_node("tools", run_tools)
        g.set_entry_point("agent")
        g.add_conditional_edges("agent", after_agent,
                                {"tools": "tools", "agent": "agent", END: END})
        g.add_conditional_edges("tools", after_tools, {"agent": "agent", END: END})
        return g.compile()

    @staticmethod
    def _run_tool(action: _Action, toolbox: Toolbox, tracer: Tracer,
                  guard: RepeatGuard) -> str:
        start = time.monotonic()
        if action.args is None:
            result = json.dumps({"error": f"{action.name}: {NOT_JSON}"})
        elif (refusal := guard.check(action.name, action.args)) is not None:
            result = json.dumps({"error": refusal})  # loop detection
        else:
            result = toolbox.execute(action.name, action.args)
        tracer.log("tool", action.name,
                   action.args if action.args is not None else action.raw_args,
                   result, latency_ms=_ms_since(start))
        return result

    @staticmethod
    def _submit(
        action: _Action,
        validator: SubmissionValidator,
        request: AgentRequest,
        tracer: Tracer,
    ) -> tuple[Extraction | None, list[str]]:
        start = time.monotonic()
        if action.args is None:
            extraction, errors = None, [NOT_JSON]
        else:
            extraction, errors = validator.validate(action.args, request.transcript)
        tracer.log(
            "submit", SUBMIT_TOOL_NAME,
            action.args if action.args is not None else action.raw_args,
            "ok" if extraction is not None else errors,
            latency_ms=_ms_since(start),
            error="; ".join(errors) or None,
        )
        return extraction, errors
