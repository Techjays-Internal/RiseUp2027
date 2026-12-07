"""Shared runner: one entry point for the CLI, the web UI and the evals (docs/DESIGN.md §8).

run_agent() loads the scene, opens a trace, runs the chosen loop ("raw" or "graph"), closes the trace and writes
runs/<run_id>.result.json next to it, so `luna apply` and the UI can read the outcome later.
"""
from __future__ import annotations

import json
import traceback
from dataclasses import asdict, dataclass
from pathlib import Path

from . import config, trace
from .tools import Session

MODES = ("raw", "graph")


@dataclass
class RunResult:
    run_id: str
    scene_id: str
    mode: str
    request: str
    verdict: str | None
    submission: dict | None
    steps: int
    model_calls: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    latency_ms: int
    trace_path: str
    stopped_reason: str
    error: str | None = None
    total_tokens: int = 0
    cost_usd: float = 0.0
    cost_estimated: bool = False  # True when the model has no known price (Sonnet-class estimate, see trace.py)

    def to_dict(self) -> dict:
        return asdict(self)


def _loop_for(mode: str):
    """The loop function for a mode. Each has the signature (session, request, tracer, max_steps)."""
    if mode == "raw":
        from .raw_agent import run_raw
        return run_raw
    if mode == "graph":
        try:
            from .agent import run_graph
        except ImportError as ex:
            raise RuntimeError(f"mode 'graph' needs luna.agent.run_graph, which could not be imported ({ex}). "
                               "Use --mode raw for now.") from ex
        return run_graph
    raise ValueError(f"unknown mode {mode!r}; use one of {', '.join(MODES)}")


def result_path(run_id: str, runs_dir: Path | None = None) -> Path:
    return (runs_dir or trace.RUNS_DIR) / f"{run_id}.result.json"


def load_result(run_id: str) -> dict:
    """Read runs/<run_id>.result.json written by run_agent."""
    return json.loads(result_path(run_id).read_text())


def run_agent(scene_id: str, request: str, mode: str = "graph", max_steps: int | None = None,
              echo: bool = True, run_id: str | None = None) -> RunResult:
    loop = _loop_for(mode)  # fail fast, before a trace file is created
    settings = config.settings()
    max_steps = max_steps or settings.max_steps
    session = Session.for_scene(scene_id)
    run_id = run_id or trace.new_run_id(scene_id, mode)
    tracer = trace.Tracer(run_id, scene_id, mode, request, settings.model, echo=echo)

    try:
        stopped_reason, steps, error = loop(session, request, tracer, max_steps)
    except Exception as ex:  # a crashed loop still gets a closed trace and a result file
        if echo:
            traceback.print_exc()
        stopped_reason, steps, error = "error", tracer.model_calls, f"{type(ex).__name__}: {ex}"

    verdict = session.submission["verdict"] if session.submission else None
    summary = tracer.end(verdict, stopped_reason, steps, error)
    result = RunResult(
        run_id=run_id, scene_id=scene_id, mode=mode, request=request, verdict=verdict,
        submission=session.submission, steps=steps,
        model_calls=summary["model_calls"], tool_calls=summary["tool_calls"],
        input_tokens=summary["input_tokens"], output_tokens=summary["output_tokens"],
        latency_ms=summary["latency_ms"], trace_path=str(tracer.path),
        stopped_reason=stopped_reason, error=error,
        total_tokens=summary["total_tokens"], cost_usd=summary["cost_usd"], cost_estimated=summary["cost_estimated"],
    )
    result_path(run_id, tracer.dir).write_text(json.dumps(result.to_dict(), indent=2, default=str) + "\n")
    return result
