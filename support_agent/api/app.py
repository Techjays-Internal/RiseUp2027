"""FastAPI app: the agent over HTTP for the web UI.

  uv run python -m support_agent serve      ->  http://127.0.0.1:8765  (API docs at /docs)

Endpoints (week 1):
  GET  /api/health            LLM endpoint + database status + agent mode
  POST /api/sessions          new chat session; gives the run id before the first message (live trace)
  POST /api/chat              one customer message -> agent reply, case stage, turn stats
  GET  /api/traces/{run_id}   step-by-step trace of a conversation
  GET  /api/approvals         money-out actions waiting for a human (?status=approved|rejected for history)
  POST /api/approvals/{id}    approve or reject one (P2)

If the UI has been built (web/dist), it is served at / as well.
`create_app` is a factory so tests can pass their own settings and a fake agent.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from ..agents.llm import gateway_health
from ..config import ROOT, Settings, get_settings
from ..store.approvals import ApprovalError, decide, list_approvals
from ..store.seed import ensure_db
from .models import (ApprovalDecision, ApprovalItem, ChatRequest, ChatResponse, Health, SessionCreated, Stage,
                     TraceResponse, TurnStats)
from .sessions import AgentFactory, SessionStore

RUN_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
DEFAULT_DIST = ROOT / "web" / "dist"


def create_app(settings: Settings | None = None, *, agent_factory: AgentFactory | None = None,
               dist: Path | None = DEFAULT_DIST) -> FastAPI:
    settings = settings or get_settings()
    ensure_db(settings.db_path, settings.store_today)
    store = SessionStore(settings, agent_factory)
    app = FastAPI(title="Cartwheel order resolution agent API", version="0.1.0")

    @app.get("/api/health", response_model=Health)
    def health() -> Health:
        ok, msg = gateway_health(settings)
        return Health(ok=ok, llm_message=msg, model=settings.agent_model, store_today=str(settings.store_today),
                      agent_mode=settings.agent_mode)

    @app.post("/api/sessions", response_model=SessionCreated)
    def new_session() -> SessionCreated:
        session = store.get_or_create(None)  # same store, same MAX_SESSIONS limit as /api/chat
        return SessionCreated(session_id=session.id, run_id=session.tracer.run_id)

    @app.post("/api/chat", response_model=ChatResponse)
    def chat(req: ChatRequest) -> ChatResponse:
        session = store.get_or_create(req.session_id)
        with session.lock:  # one turn at a time per conversation
            before = session.tracer.summary()
            reply = session.agent.reply(req.message)
            after = session.tracer.summary()
            session.tracer.log("turn_summary", **after)
        turn = TurnStats(model_calls=after["model_calls"] - before["model_calls"],
                         tool_calls=after["tool_calls"] - before["tool_calls"],
                         total_tokens=after["total_tokens"] - before["total_tokens"],
                         est_cost_usd=round(after["est_cost_usd"] - before["est_cost_usd"], 6),
                         wall_ms=after["wall_ms"] - before["wall_ms"])
        return ChatResponse(session_id=session.id, run_id=session.tracer.run_id, reply=reply,
                            stage=Stage(**session.stage()), turn=turn)

    @app.get("/api/traces/{run_id}", response_model=TraceResponse)
    def trace(run_id: str) -> TraceResponse:
        if not RUN_ID.match(run_id):
            raise HTTPException(400, "Invalid run id")
        path = settings.trace_dir / f"{run_id}.jsonl"
        if not path.exists():
            raise HTTPException(404, "Trace not found")
        events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return TraceResponse(run_id=run_id, events=events)

    @app.get("/api/approvals", response_model=list[ApprovalItem])
    def approvals(status: str = "pending_approval") -> list[ApprovalItem]:
        if status not in ("pending_approval", "approved", "rejected"):
            raise HTTPException(422, "status must be pending_approval, approved or rejected")
        return [ApprovalItem(**r) for r in list_approvals(settings.db_path, status)]

    @app.post("/api/approvals/{action_id}", response_model=ApprovalItem)
    def approve(action_id: int, body: ApprovalDecision) -> ApprovalItem:
        try:
            return ApprovalItem(**decide(settings.db_path, action_id, body.decision, body.reviewer, body.note))
        except ApprovalError as e:
            raise HTTPException(e.status_code, str(e)) from e

    if dist is not None and (dist / "index.html").exists():
        _serve_ui(app, dist)
    return app


def _serve_ui(app: FastAPI, dist: Path) -> None:
    """Serve the built React app; unknown paths fall back to index.html (client-side routes)."""
    if (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")
    root = dist.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        file = (dist / path).resolve()
        if path and file.is_file() and root in file.parents:
            return FileResponse(file)
        return FileResponse(dist / "index.html")
