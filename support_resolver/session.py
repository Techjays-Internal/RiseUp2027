"""Run one case (ticket + seed overrides) against a fresh store and report what changed.

Shared by the CLI and the eval runner.
"""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.memory import InMemorySaver
from openai import OpenAI

from support_resolver.agent.agent_langgraph import resume_langgraph, run_ticket_langgraph
from support_resolver.agent.agent_multi import resume_multi, run_ticket_multi
from support_resolver.agent.loop_raw import RunResult, run_ticket
from support_resolver.agent.outcome import derive_outcome
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.store.snapshot import snapshot
from support_resolver.tools import Approver, ToolContext, make_context
from support_resolver.trace.tracer import Tracer

AgentFn = Callable[[dict, ToolContext, Settings, Tracer], RunResult]

MAX_RESUMES = 3  # resume rounds per case: a run that keeps pausing stays paused after this many


def make_approver(decision: str | None) -> Approver | None:
    if decision is None:
        return None
    return lambda request: decision  # type: ignore[return-value]


def make_client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=settings.timeout)


def _run_raw(ticket: dict, ctx: ToolContext, settings: Settings, tracer: Tracer) -> RunResult:
    return run_ticket(ticket, ctx, settings, make_client(settings), tracer)


AGENTS: dict[str, AgentFn] = {"langgraph": run_ticket_langgraph, "raw": _run_raw, "multi": run_ticket_multi}

# Loops that pause at a gated action and are resumed in-process: name -> (run function, resume function).
PAUSING: dict[str, tuple[Callable[..., RunResult], Callable[..., RunResult]]] = {
    "langgraph": (run_ticket_langgraph, resume_langgraph),
    "multi": (run_ticket_multi, resume_multi),
}


@dataclass
class CaseRun:
    result: RunResult  # the segments merged into one (see merge_results)
    before: dict
    after: dict
    trace_path: Path  # the first segment's trace
    segments: list[RunResult] = field(default_factory=list)
    trace_paths: list[Path] = field(default_factory=list)


def merge_results(segments: list[RunResult]) -> RunResult:
    """One result for a run split into a paused segment and its resumed ones.

    Reply, stop reason and pending approvals come from the last segment; actions and tool calls are
    concatenated and totals and steps summed (cost is None if any segment's is). The run id and thread
    are the first segment's. The outcome is the last segment's while it is paused; otherwise it is
    derived from every segment's actions except the pending_approval markers (they were decided on
    resume), so a remedy done before the pause, such as an auto refund in the same batch, still counts,
    as it does in the raw loop.
    """
    if len(segments) == 1:
        return segments[0]
    first, last = segments[0], segments[-1]
    actions = [a for s in segments for a in s.actions]
    outcome = last.outcome
    if last.stop_reason != "paused":
        outcome = derive_outcome([a for a in actions if a["type"] != "pending_approval"])
    totals: dict = {}
    for seg in segments:
        for key, value in seg.totals.items():
            if key == "cost_usd" and (value is None or totals.get(key, 0.0) is None):
                totals[key] = None
            else:
                totals[key] = totals.get(key, 0) + value
    if totals.get("cost_usd") is not None:
        totals["cost_usd"] = round(totals["cost_usd"], 6)
    return replace(last, run_id=first.run_id, outcome=outcome, steps=sum(s.steps for s in segments),
                   actions=actions,
                   tools_called=[t for s in segments for t in s.tools_called],
                   totals=totals, resumed_from=None, thread_id=first.thread_id)


def _run_pausing(name: str, ticket: dict, conn, decision: str | None, settings: Settings, run_id: str,
                 model: BaseChatModel | None, checkpointer) -> tuple[list[RunResult], list[Path]]:
    """Run the ticket on the pausing loop `name` with no approver so a gated action pauses, then resume
    in-process with `decision` for every pending item (no note) while the run keeps pausing, up to
    MAX_RESUMES rounds. Each resume gets the segment it continues as `previous`."""
    run_fn, resume_fn = PAUSING[name]
    checkpointer = checkpointer if checkpointer is not None else InMemorySaver()
    tracer = Tracer(run_id, settings.runs_dir, model=settings.model)
    ctx = make_context(conn, ticket["from"], None, tool_timeout_s=settings.tool_timeout_s,
                       disabled_tools=settings.disabled_tools)
    result = run_fn(ticket, ctx, settings, tracer, model=model, checkpointer=checkpointer)
    segments, paths = [result], [tracer.path]
    thread_id = result.thread_id or run_id
    rounds = 0
    while result.stop_reason == "paused" and decision is not None and rounds < MAX_RESUMES:
        rounds += 1
        seg_id = f"{run_id}-resume" if rounds == 1 else f"{run_id}-resume-{rounds}"
        tracer = Tracer(seg_id, settings.runs_dir, model=settings.model)
        ctx = make_context(conn, ticket["from"], None, tool_timeout_s=settings.tool_timeout_s,
                           disabled_tools=settings.disabled_tools)
        decisions = {p.approval_id: (decision, None) for p in result.pending}
        result = resume_fn(thread_id, result.pending, decisions, ctx, settings, tracer, model=model,
                           checkpointer=checkpointer, resumed_from=segments[-1].run_id, ticket=ticket,
                           previous=result)
        segments.append(result)
        paths.append(tracer.path)
    return segments, paths


def run_case(ticket: dict, overrides: dict | None, decision: str | None, settings: Settings, run_id: str,
             *, agent: str | AgentFn = "langgraph", keep_db: bool = False, keep_if_paused: bool = False,
             checkpointer=None, model: BaseChatModel | None = None) -> CaseRun:
    """Run one case on a fresh store.

    With a pausing agent ("langgraph" or "multi", see PAUSING) a gated action pauses the run
    (checkpointer: an InMemorySaver unless given) and, when `decision` is set, the run is resumed right
    away with it as further trace segments (`<run_id>-resume`, ...). Other agents run once with
    `decision` as a synchronous approver. keep_if_paused keeps the store when the final segment is
    paused (the CLI resumes it later). `model` overrides the LangGraph chat model (tests).
    """
    segments: list[RunResult] = []
    pausing = isinstance(agent, str) and agent in PAUSING
    db_path = build_db(settings.runs_dir / f"{run_id}.db", overrides)
    conn = connect(db_path)
    try:
        before = snapshot(conn)
        if pausing:
            segments, paths = _run_pausing(agent, ticket, conn, decision, settings, run_id, model, checkpointer)
        else:
            agent_fn = AGENTS[agent] if isinstance(agent, str) else agent
            ctx = make_context(conn, ticket["from"], make_approver(decision),
                               tool_timeout_s=settings.tool_timeout_s, disabled_tools=settings.disabled_tools)
            tracer = Tracer(run_id, settings.runs_dir, model=settings.model)
            segments, paths = [agent_fn(ticket, ctx, settings, tracer)], [tracer.path]
        after = snapshot(conn)
    finally:
        conn.close()
        paused = bool(segments) and pausing and segments[-1].stop_reason == "paused"
        if not keep_db and not (keep_if_paused and paused):
            db_path.unlink(missing_ok=True)
    return CaseRun(merge_results(segments), before, after, paths[0], segments, paths)
