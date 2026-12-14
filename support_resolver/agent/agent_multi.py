"""Router + specialists agent (experiment beside the default single LangGraph agent).

One router call picks 1 to 3 specialists in order; each specialist is a create_agent graph with its own
prompt and tool subset, built from the same blocks as the single agent (middleware, guard, trace
callbacks). They run one after another on the same ticket: each on its own thread
f"{thread_id}:{name}", the next one starting from the previous one's message history plus a handoff
note. Only the last specialist can reply. One tracer, one step count and one guard cover the whole
segment, so the router's call counts toward the step and cost caps. If routing fails, the run falls
back to the single agent's prompt and full tool set (route ["fallback"]), and the trace says why.
"""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver

from support_resolver.agent.agent_langgraph import (TraceCallbacks, _default_model, _guard, build_agent,
                                                    finish_segment, invoke_until_stop, lc_tools)
from support_resolver.agent.loop_raw import RunResult
from support_resolver.agent.prompt import SYSTEM_PROMPT, user_message
from support_resolver.agent.prompt_multi import ROUTER_PROMPT, SPECIALIST_NAMES, handoff_message, specialist_prompt
from support_resolver.config import Settings
from support_resolver.harness.pause import PendingApproval, resume_command
from support_resolver.harness.retry import call_with_retries
from support_resolver.tools import REGISTRY, ToolContext
from support_resolver.trace.tracer import Tracer

FALLBACK = "fallback"
MAX_SPECIALISTS = 3

_SHARED = ("get_order", "get_customer", "list_orders", "search_policy", "escalate_to_human", "send_reply")
SPECIALIST_TOOLS: dict[str, tuple[str, ...]] = {
    "refunds": _SHARED + ("check_refund_eligibility", "check_replacement_eligibility", "issue_refund",
                          "create_replacement"),
    "cancellations": _SHARED + ("cancel_order",),
    "orders": _SHARED,
    FALLBACK: tuple(REGISTRY),
}

ROUTE_TOOL = {
    "type": "function",
    "function": {
        "name": "route",
        "description": "Send the ticket to the specialists who should work on it, in order. The last one replies.",
        "parameters": {
            "type": "object",
            "properties": {
                "specialists": {"type": "array", "minItems": 1, "maxItems": MAX_SPECIALISTS,
                                "items": {"type": "string", "enum": list(SPECIALIST_NAMES)}},
                "reason": {"type": "string", "description": "One line on why."},
            },
            "required": ["specialists", "reason"],
        },
    },
}


def parse_route(tool_calls: list[dict]) -> tuple[list[str] | None, str]:
    """The specialists named by the first `route` call, deduplicated in order and capped at 3, with the
    router's reason; (None, why) when there is no route call, the list is empty or names an unknown one."""
    call = next((c for c in tool_calls if c.get("name") == "route"), None)
    if call is None:
        return None, "no route call"
    args = call.get("args") or {}
    names = args.get("specialists")
    if not isinstance(names, list):
        return None, f"specialists is not a list: {names!r}"
    if not names:
        return None, "empty route"
    unknown = [n for n in names if n not in SPECIALIST_NAMES]
    if unknown:
        return None, f"unknown specialist(s): {', '.join(map(str, unknown))}"
    ordered = list(dict.fromkeys(names))[:MAX_SPECIALISTS]
    return ordered, str(args.get("reason") or "")


def _route(ticket: dict, model: BaseChatModel, settings: Settings, tracer: Tracer,
           callbacks: TraceCallbacks) -> list[str]:
    """One traced router call (retried on transient errors). Returns the route, or ["fallback"]."""
    callbacks.agent = "router"
    messages = [SystemMessage(ROUTER_PROMPT), HumanMessage(user_message(ticket))]
    try:
        bound = model.bind_tools([ROUTE_TOOL])
        msg = call_with_retries(lambda: bound.invoke(messages, config={"callbacks": [callbacks]}), tracer=tracer,
                                step=callbacks.step + 1, retries=settings.model_retries,
                                backoff=settings.retry_backoff_s)
        names, reason = parse_route(list(getattr(msg, "tool_calls", None) or []))
    except Exception as e:  # a failed router call must not crash the run
        # a transient failure left the step marked for a retry; none comes, so the failed call keeps its step
        callbacks.clear_pending_retry()
        names, reason = None, f"{type(e).__name__}: {e}"
    if names is None:
        tracer.event("router_fallback", step=callbacks.step, reason=reason)
        return [FALLBACK]
    tracer.event("route", step=callbacks.step, specialists=names, reason=reason)
    return names


class _Run:
    """State shared by every agent of one segment: model, callbacks, guard, checkpointer and thread."""

    def __init__(self, ctx: ToolContext, settings: Settings, tracer: Tracer, model: BaseChatModel | None,
                 checkpointer, thread_id: str | None):
        self.ctx, self.settings, self.tracer = ctx, settings, tracer
        self.model = model or _default_model(settings)
        self.callbacks = TraceCallbacks(tracer)
        self.guard, self.guard_state = _guard(self.callbacks, tracer, settings)
        # Without a caller checkpointer, a private in-memory one still holds each specialist's history
        # for the next; gated actions then ask ctx.approver as in the single agent (no pause).
        self.checkpointer = checkpointer if checkpointer is not None else InMemorySaver()
        self.thread_id = thread_id or tracer.run_id
        # run-level config: finish_segment reads the thread id from it (None without a caller checkpointer)
        self.config: dict = {"configurable": {"thread_id": self.thread_id}} if checkpointer is not None else {}

    def agent(self, name: str, final: bool):
        if name == FALLBACK:
            prompt = SYSTEM_PROMPT
            tools = SPECIALIST_TOOLS[FALLBACK]
        else:
            prompt = specialist_prompt(name, final)
            tools = tuple(t for t in SPECIALIST_TOOLS[name] if final or t != "send_reply")
        disabled = tuple(t for t in REGISTRY if t not in tools) + tuple(self.settings.disabled_tools)
        agent = build_agent(self.model, lc_tools(disabled), prompt, self.checkpointer, self.callbacks, self.guard,
                            self.settings)
        config = {"recursion_limit": 3 * self.settings.max_steps + 2, "callbacks": [self.callbacks],
                  "configurable": {"thread_id": f"{self.thread_id}:{name}"}}
        return agent, config

    def run_specialists(self, route: list[str], start: int, first_input,
                        first_agent=None) -> tuple[str, str | None, list, str | None]:
        """Run route[start:] in order. first_input goes to route[start] (a ticket message or a resume
        Command); each later one gets the previous one's history plus a handoff note.
        Returns (stop_reason, error, interrupts, paused_agent)."""
        last = len(route) - 1
        stop, error, interrupts = "max_steps", None, []
        prev_state = None
        for i in range(start, len(route)):
            name, final = route[i], i == last
            if i == start and first_agent is not None:
                agent, config = first_agent
            else:
                agent, config = self.agent(name, final)
            if i == start:
                inp = first_input
            else:
                inp = {"messages": list(prev_state) + [HumanMessage(handoff_message(name))]}
            self.callbacks.agent = name
            stop, error, interrupts = invoke_until_stop(agent, inp, self.ctx, self.settings, self.callbacks,
                                                        self.guard_state, config, self.checkpointer,
                                                        expect_reply=final)
            if stop == "paused":
                return stop, error, interrupts, name
            if stop is not None:
                return stop, error, interrupts, None
            if final:  # expect_reply=True never returns None; kept as a guard for a concrete stop reason
                return "no_reply", error, interrupts, None
            # the system prompt is not part of the graph state, so the history carries no specialist prompt
            prev_state = agent.get_state(config).values["messages"]
        return stop or "no_reply", error, interrupts, None

    def finish(self, stop: str, error: str | None, interrupts: list, route: list[str],
               paused_agent: str | None) -> RunResult:
        result = finish_segment(self.ctx, self.tracer, self.callbacks, stop, error, interrupts, self.config)
        result.route = list(route)
        result.paused_agent = paused_agent if result.stop_reason == "paused" else None
        return result


def run_ticket_multi(ticket: dict, ctx: ToolContext, settings: Settings, tracer: Tracer,
                     model: BaseChatModel | None = None, *, checkpointer=None,
                     thread_id: str | None = None) -> RunResult:
    """Run one ticket through the router and its specialists. With a checkpointer, a gated action pauses
    the run (stop_reason "paused", paused_agent set) so resume_multi can continue it; without one, gated
    actions ask ctx.approver synchronously."""
    run = _Run(ctx, settings, tracer, model, checkpointer, thread_id)
    start = {"ticket": ticket, "model": settings.model, "max_steps": settings.max_steps, "loop": "multi"}
    if checkpointer is not None:
        ctx.pause_for_approval = True
        start["thread_id"] = run.thread_id
    tracer.event("run_start", **start)
    route = _route(ticket, run.model, settings, tracer, run.callbacks)
    stop, error, interrupts, paused = run.run_specialists(
        route, 0, {"messages": [HumanMessage(user_message(ticket))]})
    return run.finish(stop, error, interrupts, route, paused)


def resume_multi(thread_id: str, pending: list[PendingApproval], decisions: dict[int, tuple[str, str | None]],
                 ctx: ToolContext, settings: Settings, tracer: Tracer, model: BaseChatModel | None = None, *,
                 checkpointer, resumed_from: str, ticket: dict | None = None, previous: RunResult) -> RunResult:
    """Continue a paused multi-agent run: resume the specialist it paused in (previous.paused_agent) with
    the reviewer's decisions, then run the rest of previous.route. A new trace segment, as resume_langgraph.

    Raises ValueError before anything runs if a decision is missing, previous is not a paused multi-agent
    run, or the specialist's thread is not waiting on exactly these approvals.
    """
    command = resume_command(pending, decisions)  # raises ValueError before anything runs if one is missing
    route, name = previous.route, previous.paused_agent
    if not route or name is None or name not in route:
        raise ValueError("previous run is not a paused multi-agent run")
    index = route.index(name)
    run = _Run(ctx, settings, tracer, model, checkpointer, thread_id)
    agent, config = run.agent(name, index == len(route) - 1)
    waiting = {i.id for i in agent.get_state(config).interrupts}
    if waiting != {p.interrupt_id for p in pending}:
        raise ValueError("thread is not waiting on these approvals")
    ctx.pause_for_approval = True
    ctx.resuming_approval_ids = {p.approval_id for p in pending}
    start = {"model": settings.model, "max_steps": settings.max_steps, "thread_id": thread_id,
             "resumed_from": resumed_from, "loop": "multi", "route": route, "paused_agent": name}
    if ticket is not None:
        start["ticket"] = ticket
    tracer.event("run_start", **start)
    stop, error, interrupts, paused = run.run_specialists(route, index, command, first_agent=(agent, config))
    result = run.finish(stop, error, interrupts, route, paused)
    result.resumed_from = resumed_from
    return result
