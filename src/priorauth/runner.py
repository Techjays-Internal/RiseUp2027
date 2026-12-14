"""Start, pause and resume runs. Shared by the CLI, the eval runner and the API."""
from __future__ import annotations

import time
from typing import Any

from langgraph.types import Command

from .config import get_settings
from .tracing import get_tracer, preview


def new_run_id(case_id: str) -> str:
    return f"{case_id}-{int(time.time() * 1000)}"


def config_for(run_id: str) -> dict[str, Any]:
    # thread_id = run_id so a re-run of the same case never mixes state with an earlier run.
    return {"configurable": {"thread_id": run_id}, "recursion_limit": 60}


def run_status(graph: Any, run_id: str) -> str:
    snap = graph.get_state(config_for(run_id))
    if not snap or not snap.values:
        return "unknown"
    if "clinician_review" in (snap.next or ()):
        return "awaiting_review"
    if snap.values.get("clinician_review"):
        return "completed"
    return "running" if snap.next else "stopped"


def start_run(graph: Any, case_id: str, run_id: str | None = None) -> dict[str, Any]:
    """Run a case until it pauses at clinician_review. Returns the packet."""
    run_id = run_id or new_run_id(case_id)
    settings = get_settings()
    tracer = get_tracer(run_id)
    tracer.log("run_start", case_id=case_id, model=settings.model, endpoint=settings.endpoint_host,
               max_steps=settings.max_steps)
    config = config_for(run_id)
    try:
        graph.invoke({"case_id": case_id, "run_id": run_id}, config)
    except Exception as exc:
        tracer.log("error", message=preview(f"{type(exc).__name__}: {exc}", 800), **tracer.totals())
        raise
    snap = graph.get_state(config)
    paused = "clinician_review" in (snap.next or ())
    if paused:
        tracer.log("interrupt", node="clinician_review", message="Paused for clinician review",
                   **tracer.totals())
    return {"run_id": run_id, "case_id": case_id, "paused_at_clinician_review": paused,
            "packet": snap.values.get("packet"), "totals": tracer.totals()}


def resume_run(graph: Any, run_id: str, decision: dict[str, Any]) -> dict[str, Any]:
    config = config_for(run_id)
    if run_status(graph, run_id) != "awaiting_review":
        raise ValueError(f"run {run_id} is not awaiting clinician review")
    tracer = get_tracer(run_id)
    tracer.log("resume", node="clinician_review", decision=decision.get("decision"))
    graph.invoke(Command(resume=decision), config)
    snap = graph.get_state(config)
    tracer.log("run_end", status=snap.values.get("status"), **tracer.totals())
    return {"run_id": run_id, "clinician_review": snap.values.get("clinician_review"),
            "packet": snap.values.get("packet")}
