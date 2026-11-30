"""Run one case (ticket + seed overrides) against a fresh store and report what changed.

Shared by the CLI and the eval runner.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from openai import OpenAI

from support_resolver.agent.agent_langgraph import run_ticket_langgraph
from support_resolver.agent.loop_raw import RunResult, run_ticket
from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.store.snapshot import snapshot
from support_resolver.tools import Approver, ToolContext, make_context
from support_resolver.trace.tracer import Tracer

AgentFn = Callable[[dict, ToolContext, Settings, Tracer], RunResult]


def make_approver(decision: str | None) -> Approver | None:
    if decision is None:
        return None
    return lambda request: decision  # type: ignore[return-value]


def make_client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=settings.timeout)


def _run_raw(ticket: dict, ctx: ToolContext, settings: Settings, tracer: Tracer) -> RunResult:
    return run_ticket(ticket, ctx, settings, make_client(settings), tracer)


AGENTS: dict[str, AgentFn] = {"langgraph": run_ticket_langgraph, "raw": _run_raw}


@dataclass
class CaseRun:
    result: RunResult
    before: dict
    after: dict
    trace_path: Path


def run_case(ticket: dict, overrides: dict | None, decision: str | None, settings: Settings, run_id: str,
             *, agent: str | AgentFn = "langgraph", keep_db: bool = False) -> CaseRun:
    agent_fn = AGENTS[agent] if isinstance(agent, str) else agent
    db_path = build_db(settings.runs_dir / f"{run_id}.db", overrides)
    conn = connect(db_path)
    try:
        before = snapshot(conn)
        ctx = make_context(conn, ticket["from"], make_approver(decision))
        tracer = Tracer(run_id, settings.runs_dir, model=settings.model)
        result = agent_fn(ticket, ctx, settings, tracer)
        after = snapshot(conn)
    finally:
        conn.close()
        if not keep_db:
            db_path.unlink(missing_ok=True)
    return CaseRun(result, before, after, tracer.path)
