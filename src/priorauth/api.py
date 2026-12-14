"""FastAPI backend for the coordinator UI.

    uv run uvicorn priorauth.api:app --reload --port 8010

The API uses a SqliteSaver checkpointer (the CLI and evals use MemorySaver) so a case paused
for clinician review survives a server restart and can be resumed later.
"""
from __future__ import annotations

import re
import sqlite3
import threading
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from langgraph.checkpoint.sqlite import SqliteSaver
from pydantic import BaseModel

from . import data, tracing
from .config import CHECKPOINT_DB, ROOT, get_settings
from .evaluation import CHECKS, latest_results, run_suite
from .graph import NODES, build_graph
from .runner import new_run_id, resume_run, run_status, start_run
from .schemas import ClinicianDecision
from .tracing import read_trace

CHECKPOINT_DB.parent.mkdir(parents=True, exist_ok=True)
_conn = sqlite3.connect(CHECKPOINT_DB, check_same_thread=False)
_saver = SqliteSaver(_conn)
_saver.setup()
GRAPH = build_graph(_saver)

app = FastAPI(title="Prior Auth Agent", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                   allow_methods=["*"], allow_headers=["*"])

_active: dict[str, dict[str, Any]] = {}   # run_id -> {"state": "running"|"error", "error": str|None}
_lock = threading.Lock()
_eval_state: dict[str, Any] = {"running": False, "done": [], "total": 0, "summary": None, "error": None}


# ---------------------------------------------------------------- helpers

_RUN_ID = re.compile(r"^(?P<case>.+?)-(?P<ms>\d{10,})(?:-r(?P<repeat>\d+))?$")


def parse_run_id(run_id: str) -> tuple[str, int, int]:
    """(case_id, started_ms, repeat) from `<case>-<ms>` or an eval repeat `<case>-<ms>-r<n>`."""
    m = _RUN_ID.match(run_id)
    if not m:
        raise ValueError(f"not a run id: {run_id}")
    return m["case"], int(m["ms"]), int(m["repeat"] or 0)


def _run_ids_for(case_id: str | None = None) -> list[str]:
    files = tracing.TRACES_DIR.glob(f"{case_id}-*.jsonl" if case_id else "case_*-*.jsonl")
    ids = [p.stem for p in files if _RUN_ID.match(p.stem)]
    return sorted(ids, key=lambda r: parse_run_id(r)[1:], reverse=True)


def _run_state(run_id: str) -> str:
    with _lock:
        info = _active.get(run_id)
    if info:
        return info["state"]
    status = run_status(GRAPH, run_id)
    if status == "unknown":  # e.g. checkpoint wiped: fall back to the trace
        trace = read_trace(run_id)
        if any(r["type"] == "error" for r in trace):
            return "error"
        if any(r["type"] == "clinician_decision" for r in trace):
            return "completed"
        return "orphaned" if trace else "unknown"
    return status


def _run_summary(run_id: str, trace: list[dict[str, Any]] | None = None, state: str | None = None) -> dict[str, Any]:
    # State before trace: a run only leaves "running" after its last trace line is written, so a
    # trace read after the state can never be missing the pause (the reverse order raced).
    state = state or _run_state(run_id)
    trace = read_trace(run_id) if trace is None else trace
    result = next((r for r in reversed(trace) if r["type"] == "result"), None)
    decision = next((r for r in reversed(trace) if r["type"] == "clinician_decision"), None)
    return {
        "run_id": run_id, "case_id": parse_run_id(run_id)[0], "started_ms": parse_run_id(run_id)[1],
        "state": state, "status": result["status"] if result else None,
        "decision": decision["decision"] if decision else None,
        "tokens_in": sum(r.get("tokens_in", 0) or 0 for r in trace if r["type"] == "model_call"),
        "tokens_out": sum(r.get("tokens_out", 0) or 0 for r in trace if r["type"] == "model_call"),
        "cost_usd": _trace_cost(trace),
    }


def _trace_cost(trace: list[dict[str, Any]]) -> float | None:
    costs = [r.get("cost_usd") for r in trace if r["type"] == "model_call" and not r.get("error")]
    return round(sum(costs), 6) if costs and all(c is not None for c in costs) else (0.0 if not costs else None)


def _background_run(case_id: str, run_id: str) -> None:
    try:
        start_run(GRAPH, case_id, run_id=run_id)
        with _lock:
            _active.pop(run_id, None)
    except Exception as exc:
        with _lock:
            _active[run_id] = {"state": "error", "error": f"{type(exc).__name__}: {exc}"}


# ---------------------------------------------------------------- endpoints

@app.get("/api/config")
def config() -> dict[str, Any]:
    s = get_settings()
    return {"configured": s.configured, "model": s.model or None, "endpoint": s.endpoint_host,
            "max_steps": s.max_steps, "nodes": NODES, "checks": CHECKS}


@app.get("/api/policy")
def policy() -> dict[str, Any]:
    p = data.load_policy()
    return {**p, "criteria_by_insurer": {i: data.insurer_criteria(i) for i in p["insurers"]}}


@app.get("/api/graph")
def graph_diagram() -> dict[str, str]:
    return {"mermaid": GRAPH.get_graph().draw_mermaid()}


@app.get("/api/cases")
def cases() -> list[dict[str, Any]]:
    policy_ = data.load_policy()
    out = []
    for cid in data.list_case_ids():
        b, e = data.load_bundle(cid), data.load_expected(cid) or {}
        runs = _run_ids_for(cid)
        out.append({
            "case_id": cid, "title": b.get("title", ""), "patient": b["patient"], "order": b["order"],
            "insurer": b["coverage"]["insurer"],
            "insurer_name": policy_["insurers"].get(b["coverage"]["insurer"], {}).get("name"),
            "expected_status": e.get("expected_status"),
            "latest_run": _run_summary(runs[0]) if runs else None, "run_count": len(runs),
        })
    return out


@app.get("/api/cases/{case_id}")
def case_detail(case_id: str) -> dict[str, Any]:
    try:
        b = data.load_bundle(case_id)
    except KeyError:
        raise HTTPException(404, f"unknown case {case_id}")
    notes = [{**{k: v for k, v in n.items() if k != "file"}, "text": data.note_text(case_id, n["id"])}
             for n in b.get("notes", [])]
    return {"bundle": {**b, "notes": notes}, "expected": data.load_expected(case_id),
            "runs": [_run_summary(r) for r in _run_ids_for(case_id)]}


class StartRun(BaseModel):
    case_id: str


@app.post("/api/runs")
def create_run(body: StartRun) -> dict[str, Any]:
    if body.case_id not in data.list_case_ids():
        raise HTTPException(404, f"unknown case {body.case_id}")
    if not get_settings().configured:
        raise HTTPException(400, "Model not configured: set OPENAI_API_KEY and MODEL_NAME in .env")
    run_id = new_run_id(body.case_id)
    with _lock:
        _active[run_id] = {"state": "running", "error": None}
    threading.Thread(target=_background_run, args=(body.case_id, run_id), daemon=True).start()
    return {"run_id": run_id}


@app.get("/api/runs")
def runs(case_id: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
    return [_run_summary(r) for r in _run_ids_for(case_id)[:limit]]


@app.get("/api/runs/{run_id}")
def run_detail(run_id: str) -> dict[str, Any]:
    state = _run_state(run_id)  # before reading the trace, see _run_summary
    trace = read_trace(run_id)
    if not trace:
        with _lock:
            if run_id not in _active:
                raise HTTPException(404, f"unknown run {run_id}")
    snap = GRAPH.get_state({"configurable": {"thread_id": run_id}})
    values = snap.values if snap else {}
    with _lock:
        err = (_active.get(run_id) or {}).get("error")
    result = next((r for r in reversed(trace) if r["type"] == "result"), None)
    err = err or next((r.get("message") for r in trace if r["type"] == "error"), None)
    return {
        **_run_summary(run_id, trace=trace, state=state),
        "packet": values.get("packet") or (result or {}).get("output"),
        "clinician_review": values.get("clinician_review"),
        "evidence": [{k: v for k, v in e.items() if k != "content"} for e in values.get("evidence", [])],
        "trace": trace, "error": err,
    }


@app.get("/api/runs/{run_id}/evidence/{evidence_id}")
def evidence_item(run_id: str, evidence_id: str) -> dict[str, Any]:
    snap = GRAPH.get_state({"configurable": {"thread_id": run_id}})
    for e in (snap.values if snap else {}).get("evidence", []):
        if e["id"] == evidence_id:
            return e
    found = data.find_record(parse_run_id(run_id)[0], evidence_id)
    if found:
        return {"id": evidence_id, "kind": found[0], "summary": "", "content": found[1]}
    raise HTTPException(404, "not found")


@app.post("/api/runs/{run_id}/review")
def review(run_id: str, body: ClinicianDecision) -> dict[str, Any]:
    try:
        return resume_run(GRAPH, run_id, body.model_dump())
    except ValueError as exc:
        raise HTTPException(409, str(exc))


class StartEvals(BaseModel):
    case_ids: list[str] | None = None
    concurrency: int = 3


def _background_evals(case_ids: list[str] | None, concurrency: int) -> None:
    try:
        summary = run_suite(GRAPH, case_ids, concurrency, on_result=lambda r: _eval_state["done"].append(r))
        _eval_state["summary"] = summary
    except Exception as exc:
        _eval_state["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        _eval_state["running"] = False


@app.post("/api/evals")
def start_evals(body: StartEvals) -> dict[str, Any]:
    if _eval_state["running"]:
        raise HTTPException(409, "evals already running")
    if not get_settings().configured:
        raise HTTPException(400, "Model not configured: set OPENAI_API_KEY and MODEL_NAME in .env")
    # The UI runs the dev split; the held-out split is only run once, from the CLI (evals/run_evals.py --final).
    ids = body.case_ids or data.load_splits().get("dev") or [c for c in data.list_case_ids() if data.load_expected(c)]
    _eval_state.update(running=True, done=[], total=len(ids), summary=None, error=None)
    threading.Thread(target=_background_evals, args=(ids, body.concurrency), daemon=True).start()
    return {"total": len(ids)}


@app.get("/api/evals/current")
def evals_current() -> dict[str, Any]:
    return {k: _eval_state[k] for k in ("running", "done", "total", "error")}


@app.get("/api/evals/latest")
def evals_latest() -> dict[str, Any] | None:
    return latest_results()


# ---------------------------------------------------------------- built frontend (optional)

DIST = ROOT / "frontend" / "dist"
if DIST.exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        target = (DIST / path).resolve()
        if path and target.is_file() and DIST.resolve() in target.parents:
            return FileResponse(target)
        return FileResponse(DIST / "index.html")
