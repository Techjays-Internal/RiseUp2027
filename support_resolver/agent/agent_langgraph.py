"""The agent on LangGraph (langchain.agents.create_agent). It replaces only the hand-written loop.

Tools, policy and argument validation stay in our code behind call_tool; the graph only decides
when to call the model and runs the requested tools (in parallel, on worker threads). Stop
reasons, trace events and RunResult match loop_raw, so the two are interchangeable.
"""

import json
import os
import threading
import time
from typing import Any
from uuid import UUID

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call
from langchain.tools import ToolRuntime
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphRecursionError

from support_resolver.agent.loop_raw import NUDGE, RunResult
from support_resolver.agent.outcome import derive_outcome
from support_resolver.agent.prompt import SYSTEM_PROMPT, user_message
from support_resolver.config import Settings
from support_resolver.tools import REGISTRY, ToolContext, call_tool
from support_resolver.tools.registry import ACT_TOOLS, ACT_WITH_REPLY, ALREADY_REPLIED
from support_resolver.trace.tracer import Tracer
# Nothing may leave the machine except calls to SubAPI, so LangChain/LangSmith tracing is forced off.
os.environ["LANGSMITH_TRACING"] = "false"
os.environ["LANGCHAIN_TRACING_V2"] = "false"


def _replied(ctx: ToolContext) -> bool:
    return any(a["type"] == "reply" for a in ctx.actions)


def _requested_calls(runtime: ToolRuntime) -> list[dict]:
    """Tool calls of the AIMessage that requested this call: the last AIMessage in the state."""
    msg = next((m for m in reversed(runtime.state["messages"]) if isinstance(m, AIMessage)), None)
    return msg.tool_calls if msg is not None else []


def _adapt(name: str) -> StructuredTool:
    t = REGISTRY[name]

    def invoke(runtime: ToolRuntime[ToolContext], **args: Any) -> str:
        # Parallel calls run in any order on worker threads, so the batch rules are decided from the
        # request, not from what has run so far.
        ctx = runtime.context
        replies = [c["id"] for c in _requested_calls(runtime) if c["name"] == "send_reply"]
        if _replied(ctx) or (name == "send_reply" and replies and runtime.tool_call_id != replies[0]):
            result = ALREADY_REPLIED  # only the batch's first send_reply is sent
        elif name in ACT_TOOLS and replies:
            result = ACT_WITH_REPLY
        else:
            result = call_tool(name, args, ctx)
        return json.dumps(result, default=str)

    return StructuredTool.from_function(func=invoke, name=t.name, description=t.description,
                                        args_schema=t.parameters, return_direct=(name == "send_reply"))


def lc_tools() -> list[StructuredTool]:
    return [_adapt(n) for n in REGISTRY]


def _ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


class TraceCallbacks(BaseCallbackHandler):
    """Writes the same model_call and tool_call events as loop_raw from LangChain callbacks."""

    def __init__(self, tracer: Tracer):
        self.tracer = tracer
        self.step = 0  # model calls started so far
        self._model: dict[UUID, tuple[float, int]] = {}
        self._tools: dict[UUID, tuple[float, int, str, Any]] = {}
        self._lock = threading.Lock()

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kw):
        with self._lock:
            self.step += 1
            self._model[run_id] = (time.perf_counter(), self.step)

    def on_llm_end(self, response, *, run_id: UUID, **kw):
        with self._lock:
            t0, step = self._model.pop(run_id, (time.perf_counter(), self.step))
        msg = response.generations[0][0].message
        u = getattr(msg, "usage_metadata", None) or {}
        self.tracer.event(
            "model_call", step=step, latency_ms=_ms(t0),
            prompt_tokens=u.get("input_tokens", 0), completion_tokens=u.get("output_tokens", 0),
            content=msg.content,
            tool_calls=[{"id": c.get("id"), "name": c["name"], "arguments": c["args"]} for c in msg.tool_calls],
        )

    def on_llm_error(self, error, *, run_id: UUID, **kw):
        with self._lock:
            self._model.pop(run_id, None)

    def on_tool_start(self, serialized, input_str, *, run_id: UUID, inputs=None, **kw):
        with self._lock:
            self._tools[run_id] = (time.perf_counter(), self.step, serialized.get("name"),
                                   inputs if inputs is not None else input_str)

    def on_tool_end(self, output, *, run_id: UUID, **kw):
        with self._lock:
            t0, step, name, args = self._tools.pop(run_id)
        content = getattr(output, "content", output)
        try:
            result = json.loads(content) if isinstance(content, str) else content
        except json.JSONDecodeError:
            result = content
        self.tracer.event("tool_call", step=step, name=name, args=args, result=result, latency_ms=_ms(t0))

    def on_tool_error(self, error, *, run_id: UUID, **kw):
        with self._lock:
            t0, step, name, args = self._tools.pop(run_id, (time.perf_counter(), self.step, None, None))
        self.tracer.event("tool_call", step=step, name=name, args=args,
                          result={"error": f"{type(error).__name__}: {error}"}, latency_ms=_ms(t0))


def _default_model(settings: Settings) -> BaseChatModel:
    return ChatOpenAI(model=settings.model, base_url=settings.base_url, api_key=settings.api_key,
                      max_retries=0, timeout=settings.timeout,
                      use_responses_api=False)  # SubAPI has no Responses API (auto-picked for codex models)


def _guard(callbacks: "TraceCallbacks", max_steps: int):
    """Middleware that ends the run without calling the model once a reply is sent or the steps run out.

    return_direct on send_reply only ends the graph when every call in the batch is return_direct,
    so a reply sent next to a lookup would otherwise go back to the model; and the recursion limit
    alone would allow one model call more than loop_raw makes. An AIMessage without tool calls ends
    the graph. This runs inside the model node, so it adds no graph step.
    """
    state = {"capped": False}

    @wrap_model_call
    def guard(request, handler):
        if _replied(request.runtime.context):
            return AIMessage(content="")
        if callbacks.step >= max_steps:
            state["capped"] = True
            return AIMessage(content="")
        return handler(request)

    return guard, state


def run_ticket_langgraph(ticket: dict, ctx: ToolContext, settings: Settings, tracer: Tracer,
                         model: BaseChatModel | None = None) -> RunResult:
    callbacks = TraceCallbacks(tracer)
    guard, guard_state = _guard(callbacks, settings.max_steps)
    agent = create_agent(model or _default_model(settings), tools=lc_tools(), system_prompt=SYSTEM_PROMPT,
                         context_schema=ToolContext, middleware=[guard])
    tracer.event("run_start", ticket=ticket, model=settings.model, max_steps=settings.max_steps)
    stop_reason, error = "max_steps", None
    config = {"recursion_limit": 2 * settings.max_steps + 1, "callbacks": [callbacks]}

    try:
        out = agent.invoke({"messages": [HumanMessage(user_message(ticket))]}, config=config, context=ctx)
        # The model stopped without replying to the customer: nudge once (if steps are left), then fail the run.
        if not _replied(ctx) and callbacks.step < settings.max_steps:
            agent.invoke({"messages": out["messages"] + [HumanMessage(NUDGE)]}, config=config, context=ctx)
            if not _replied(ctx) and not guard_state["capped"]:
                stop_reason = "no_reply"
        if _replied(ctx):
            stop_reason = "final"
    except GraphRecursionError:
        stop_reason = "max_steps"
    except Exception as e:  # API failure or a malformed response
        stop_reason, error = "error", f"{type(e).__name__}: {e}"

    step = callbacks.step
    replies = [a["message"] for a in ctx.actions if a["type"] == "reply"]
    outcome = derive_outcome(ctx.actions)
    totals = tracer.totals()
    end = {"outcome": outcome, "stop_reason": stop_reason, "steps": step, "actions": ctx.actions, "totals": totals}
    if error:
        end["error"] = error
    tracer.event("run_end", **end)
    return RunResult(tracer.run_id, outcome, stop_reason, step, replies[-1] if replies else None, ctx.actions, totals,
                     list(tracer.tool_names))
