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
from langchain.agents.middleware import before_model, wrap_model_call
from langchain.tools import ToolRuntime
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from langgraph.errors import GraphBubbleUp, GraphRecursionError

from support_resolver.agent.loop_raw import NUDGE, RunResult
from support_resolver.agent.outcome import derive_outcome
from support_resolver.agent.prompt import CHAT_SYSTEM_PROMPT, SYSTEM_PROMPT, chat_message, user_message
from support_resolver.config import Settings
from support_resolver.harness.budget import over_budget
from support_resolver.harness.compact import compaction_middleware
from support_resolver.harness.pause import PendingApproval, record_pause, resume_command
from support_resolver.harness.retry import is_transient, retry_middleware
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
                                        args_schema=t.parameters)


def lc_tools(disabled: tuple[str, ...] = ()) -> list[StructuredTool]:
    return [_adapt(n) for n in REGISTRY if n not in disabled]


def _ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


class TraceCallbacks(BaseCallbackHandler):
    """Writes the same model_call and tool_call events as loop_raw from LangChain callbacks."""

    def __init__(self, tracer: Tracer):
        self.tracer = tracer
        self.step = 0  # model calls started so far
        self._model: dict[UUID, tuple[float, int]] = {}
        self._tools: dict[UUID, tuple[float, int, str, Any]] = {}
        self._retry_step: int | None = None  # step of a transient failure whose retry is pending
        self._lock = threading.Lock()
        self.agent: str | None = None  # when set, model_call events carry agent=<value> (multi-agent runs)

    def on_chat_model_start(self, serialized, messages, *, run_id: UUID, **kw):
        with self._lock:
            if self._retry_step is None:
                self.step += 1
            self._retry_step = None  # a retried attempt reuses its logical step
            self._model[run_id] = (time.perf_counter(), self.step)

    def clear_pending_retry(self) -> None:
        """Forget a transient failure whose retry will not come, so the next model call gets a new step."""
        with self._lock:
            self._retry_step = None

    def on_llm_end(self, response, *, run_id: UUID, **kw):
        with self._lock:
            t0, step = self._model.pop(run_id, (time.perf_counter(), self.step))
        msg = response.generations[0][0].message
        u = getattr(msg, "usage_metadata", None) or {}
        label = {"agent": self.agent} if self.agent is not None else {}
        self.tracer.event(
            "model_call", step=step, latency_ms=_ms(t0),
            prompt_tokens=u.get("input_tokens", 0), completion_tokens=u.get("output_tokens", 0),
            content=msg.content,
            tool_calls=[{"id": c.get("id"), "name": c["name"], "arguments": c["args"]} for c in msg.tool_calls],
            **label,
        )

    def on_llm_error(self, error, *, run_id: UUID, **kw):
        with self._lock:
            self._model.pop(run_id, None)
            if is_transient(error):  # same test as call_with_retries; the retry reuses this step
                self._retry_step = self.step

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
        if isinstance(error, GraphBubbleUp):  # interrupt(): the call waits for a reviewer, not a failure
            self.tracer.event("tool_call", step=step, name=name, args=args,
                              result={"status": "paused_for_approval"}, latency_ms=_ms(t0))
            return
        self.tracer.event("tool_call", step=step, name=name, args=args,
                          result={"error": f"{type(error).__name__}: {error}"}, latency_ms=_ms(t0))


def _default_model(settings: Settings) -> BaseChatModel:
    return ChatOpenAI(model=settings.model, base_url=settings.base_url, api_key=settings.api_key,
                      max_retries=0, timeout=settings.timeout,
                      use_responses_api=False)  # SubAPI has no Responses API (auto-picked for codex models)


def _guard(callbacks: "TraceCallbacks", tracer: Tracer, settings: Settings):
    """Middleware that ends the run without calling the model once a reply is sent, the steps run out
    the cost cap is reached or a tool loop is detected (guard_state["stop"] then holds "max_steps",
    "cost_cap" or "loop").

    end_after_reply normally ends the graph first once a reply is sent; the reply check here is a
    backstop. The recursion limit alone would allow more model calls than loop_raw makes. An AIMessage
    without tool calls ends the graph. This runs inside the model node, so it adds no graph step.
    """
    state: dict[str, str | None] = {"stop": None}

    @wrap_model_call
    def guard(request, handler):
        if _replied(request.runtime.context):
            return AIMessage(content="")
        if request.runtime.context.loop_detected:
            state["stop"] = "loop"
            return AIMessage(content="")
        if callbacks.step >= settings.max_steps:
            state["stop"] = "max_steps"
            return AIMessage(content="")
        if over_budget(tracer, settings.max_cost_usd):
            state["stop"] = "cost_cap"
            tracer.event("cost_cap", step=callbacks.step + 1, spent_usd=tracer.totals()["cost_usd"],
                         cap_usd=settings.max_cost_usd)
            return AIMessage(content="")
        return handler(request)

    return guard, state


@before_model(can_jump_to=["end"])
def end_after_reply(state, runtime):
    """End the graph once a reply has been sent, without adding a message. send_reply is not
    return_direct, because a bounced reply (an error result) must go back to the model."""
    if _replied(runtime.context):
        return {"jump_to": "end"}
    return None


def _interrupts(agent, out: dict, config: dict) -> list:
    """Every interrupt the run is waiting on (two gated calls in one batch give two)."""
    if not out.get("__interrupt__"):
        return []
    return list(agent.get_state(config).interrupts)


def _supersede_leftovers(ctx: ToolContext, tracer: Tracer) -> None:
    """Deny approval rows this resumed segment was given but never reached.

    A gated tool discards its row from ctx.resuming_approval_ids when its interrupt gets the decision. A row
    still in the set belongs to a tool that stopped earlier on resume (for example, blocked by the other
    remedy's denial on the same order), so it would stay pending forever. Fail closed: mark it denied.
    """
    for approval_id in sorted(ctx.resuming_approval_ids):
        cur = ctx.conn.execute(
            "UPDATE approval_requests SET decision = 'denied' WHERE id = ? AND decision = 'pending'", (approval_id,)
        )
        ctx.conn.commit()
        if cur.rowcount == 1:
            row = ctx.conn.execute("SELECT action, order_id, amount FROM approval_requests WHERE id = ?",
                                   (approval_id,)).fetchone()
            tracer.event("superseded", approval_id=approval_id, action=row["action"], order_id=row["order_id"],
                         amount=row["amount"], decision="denied",
                         reason="the resumed tool never reached this review, so it was closed as denied")
    ctx.resuming_approval_ids.clear()


def invoke_until_stop(agent, first_input, ctx: ToolContext, settings: Settings, callbacks: TraceCallbacks,
                      guard_state: dict, config: dict, checkpointer, *,
                      expect_reply: bool = True) -> tuple[str | None, str | None, list]:
    """Invoke the graph (a new ticket or a resume) and nudge once if it should have replied but did not.

    Returns (stop_reason, error, interrupts). stop_reason is None only with expect_reply=False when the
    graph finished without a reply and without a stop (the caller continues); then there is no nudge.
    Writes no run_end and records no pause: finish_segment does that.
    """
    stop_reason, error, interrupts = "max_steps", None, []
    try:
        out = agent.invoke(first_input, config=config, context=ctx)
        interrupts = _interrupts(agent, out, config) if checkpointer is not None else []
        # The model stopped without replying to the customer: nudge once (if steps are left), then fail the run.
        if interrupts:
            pass  # paused: no nudge, the reply comes after the review
        elif guard_state["stop"]:
            stop_reason = guard_state["stop"]
        elif not _replied(ctx) and not expect_reply:
            stop_reason = None
        elif not _replied(ctx) and callbacks.step < settings.max_steps:
            # With a checkpointer the thread already holds the messages; without one the state is passed back.
            history = [] if checkpointer is not None else out["messages"]
            out = agent.invoke({"messages": history + [HumanMessage(NUDGE)]}, config=config, context=ctx)
            interrupts = _interrupts(agent, out, config) if checkpointer is not None else []
            if interrupts:
                pass
            elif guard_state["stop"]:
                stop_reason = guard_state["stop"]
            elif not _replied(ctx):
                stop_reason = "no_reply"
        if interrupts:
            stop_reason = "paused"
        elif _replied(ctx):
            stop_reason = "final"
    except GraphRecursionError:
        stop_reason = "max_steps"
    except Exception as e:  # API failure or a malformed response
        stop_reason, error = "model_error", f"{type(e).__name__}: {e}"
    return stop_reason, error, interrupts


def finish_segment(ctx: ToolContext, tracer: Tracer, callbacks: TraceCallbacks, stop_reason: str | None,
                   error: str | None, interrupts: list, config: dict) -> RunResult:
    """Record a pause, supersede leftover approvals, write run_end and build the RunResult."""
    pending = []
    if interrupts and stop_reason == "paused":
        try:
            pending = record_pause(ctx, interrupts, tracer)
        except Exception as e:  # as before the split: a failure while pausing is a model_error
            stop_reason, error = "model_error", f"{type(e).__name__}: {e}"
    _supersede_leftovers(ctx, tracer)
    step = callbacks.step
    replies = [a["message"] for a in ctx.actions if a["type"] == "reply"]
    # A paused segment is pending approval whatever else it did (spec 5.3), e.g. an auto refund in the same batch.
    outcome = "pending_approval" if stop_reason == "paused" else derive_outcome(ctx.actions)
    totals = tracer.totals()
    end = {"outcome": outcome, "stop_reason": stop_reason, "steps": step, "actions": ctx.actions, "totals": totals}
    if error:
        end["error"] = error
    tracer.event("run_end", **end)
    return RunResult(tracer.run_id, outcome, stop_reason, step, replies[-1] if replies else None, ctx.actions, totals,
                     list(tracer.tool_names), pending=pending,
                     thread_id=config.get("configurable", {}).get("thread_id"))


def _segment(agent, first_input, ctx: ToolContext, settings: Settings, tracer: Tracer, callbacks: TraceCallbacks,
             guard_state: dict, config: dict, checkpointer) -> RunResult:
    """Invoke the graph (a new ticket or a resume), nudge once if needed, pause or finish, and write run_end."""
    stop_reason, error, interrupts = invoke_until_stop(agent, first_input, ctx, settings, callbacks, guard_state,
                                                       config, checkpointer)
    return finish_segment(ctx, tracer, callbacks, stop_reason, error, interrupts, config)


def build_agent(model: BaseChatModel, tools: list[StructuredTool], system_prompt: str, checkpointer,
                callbacks: TraceCallbacks, guard, settings: Settings):
    """A compiled agent graph with the standard middleware. callbacks and guard come from the caller so
    several agents in one run can share one step count and one stop state; settings feed the retry policy."""
    tracer = callbacks.tracer
    return create_agent(model, tools=tools, system_prompt=system_prompt, context_schema=ToolContext,
                        checkpointer=checkpointer,
                        middleware=[end_after_reply, guard, compaction_middleware(tracer),
                                    retry_middleware(tracer, settings, lambda: callbacks.step + 1)])


def _agent(ctx: ToolContext, settings: Settings, tracer: Tracer, model: BaseChatModel | None, checkpointer,
           system_prompt: str = SYSTEM_PROMPT):
    callbacks = TraceCallbacks(tracer)
    guard, guard_state = _guard(callbacks, tracer, settings)
    agent = build_agent(model or _default_model(settings), lc_tools(settings.disabled_tools), system_prompt,
                        checkpointer, callbacks, guard, settings)
    # each step is before_model, model and tools; the guard enforces max_steps, this is only a backstop
    config = {"recursion_limit": 3 * settings.max_steps + 2, "callbacks": [callbacks]}
    return agent, callbacks, guard_state, config


def run_ticket_langgraph(ticket: dict, ctx: ToolContext, settings: Settings, tracer: Tracer,
                         model: BaseChatModel | None = None, *, checkpointer=None,
                         thread_id: str | None = None) -> RunResult:
    """Run one ticket. With a checkpointer, a gated action pauses the run (stop_reason "paused") on the
    thread `thread_id` (default: the run id) so resume_langgraph can continue it; without one, gated
    actions ask ctx.approver synchronously as before."""
    agent, callbacks, guard_state, config = _agent(ctx, settings, tracer, model, checkpointer)
    start = {"ticket": ticket, "model": settings.model, "max_steps": settings.max_steps}
    if checkpointer is not None:
        ctx.pause_for_approval = True
        config["configurable"] = {"thread_id": thread_id or tracer.run_id}
        start["thread_id"] = config["configurable"]["thread_id"]
    tracer.event("run_start", **start)
    return _segment(agent, {"messages": [HumanMessage(user_message(ticket))]}, ctx, settings, tracer, callbacks,
                    guard_state, config, checkpointer)


def run_chat_turn(text: str, customer_email: str, ctx: ToolContext, settings: Settings, tracer: Tracer, *,
                  checkpointer, thread_id: str, first_turn: bool, model: BaseChatModel | None = None,
                  earlier: str | None = None) -> RunResult:
    """Run one customer message of a live chat on the thread `thread_id`; earlier turns come from the checkpoint.
    `earlier` (first turn only) is a recap of the customer's last closed chat, passed as background.
    A gated action pauses the turn (stop_reason "paused"); resume it with resume_langgraph(system_prompt=CHAT_SYSTEM_PROMPT)."""
    agent, callbacks, guard_state, config = _agent(ctx, settings, tracer, model, checkpointer, CHAT_SYSTEM_PROMPT)
    ctx.pause_for_approval = True
    config["configurable"] = {"thread_id": thread_id}
    start = {"chat_turn": text, "customer": customer_email, "model": settings.model,
             "max_steps": settings.max_steps, "thread_id": thread_id}
    if first_turn and earlier:
        start["earlier_chat"] = earlier
    tracer.event("run_start", **start)
    message = chat_message(text, customer_email, first_turn, earlier)
    return _segment(agent, {"messages": [HumanMessage(message)]}, ctx,
                    settings, tracer, callbacks, guard_state, config, checkpointer)


def resume_langgraph(thread_id: str, pending: list[PendingApproval], decisions: dict[int, tuple[str, str | None]],
                     ctx: ToolContext, settings: Settings, tracer: Tracer, model: BaseChatModel | None = None, *,
                     checkpointer, resumed_from: str, ticket: dict | None = None,
                     system_prompt: str = SYSTEM_PROMPT, previous: RunResult | None = None) -> RunResult:
    """Continue a paused thread with the reviewer's decisions, as a new trace segment.

    `previous` (the paused segment) is accepted and ignored, so callers can resume this and
    resume_multi the same way; the checkpoint holds everything this loop needs.

    ctx is a fresh ToolContext for this segment (it is not in the checkpoint), so the holding reply sent
    by the paused segment does not count as this segment's reply. The run can pause again. `ticket`
    (at least its "from") goes into run_start so the segment's trace names the customer.
    Raises ValueError before anything runs if a decision is missing or the thread is not waiting on
    exactly these approvals (no checkpoint, already resumed, or other interrupt ids).
    """
    command = resume_command(pending, decisions)  # raises ValueError before anything runs if one is missing
    agent, callbacks, guard_state, config = _agent(ctx, settings, tracer, model, checkpointer, system_prompt)
    config["configurable"] = {"thread_id": thread_id}
    waiting = {i.id for i in agent.get_state(config).interrupts}
    if waiting != {p.interrupt_id for p in pending}:
        raise ValueError("thread is not waiting on these approvals")
    ctx.pause_for_approval = True
    ctx.resuming_approval_ids = {p.approval_id for p in pending}
    start = {"model": settings.model, "max_steps": settings.max_steps, "thread_id": thread_id,
             "resumed_from": resumed_from}
    if ticket is not None:
        start["ticket"] = ticket
    tracer.event("run_start", **start)
    result = _segment(agent, command, ctx, settings, tracer, callbacks, guard_state, config, checkpointer)
    result.resumed_from = resumed_from
    return result
