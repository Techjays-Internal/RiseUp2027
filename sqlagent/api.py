"""HTTP API for the agent.

    POST /ask     {"question": "..."}  ->  status, answer, sql, columns, rows, usage, trace
    GET  /health  database reachable?

Run:  .venv/bin/uvicorn sqlagent.api:app --port 8000
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from .db import run_sql
from .lg_agent import ask as lg_ask

app = FastAPI(title="SQL Analyst Agent", version="0.1.0",
              description="Plain-English questions in. Verified answers out, with the SQL behind them.")


class Turn(BaseModel):
    question: str
    status: str = "answered"
    answer: str
    sql: str | None = None


class AskRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000,
                          examples=["Which 5 film categories earned the most rental revenue?"])
    include_trace: bool = Field(True, description="Return the step-by-step trace of the run.")
    history: list[Turn] = Field(default_factory=list, max_length=20,
                                description="Earlier turns of the conversation, oldest first, for follow-ups.")


class AskResponse(BaseModel):
    status: Literal["answered", "needs_clarification", "cannot_answer", "refused", "error"]
    answer: str
    sql: str | None
    columns: list[str]
    rows: list[list[Any]]
    usage: dict
    run_id: str
    trace: list[dict] | None = None


@app.post("/ask", response_model=AskResponse)
def ask(req: AskRequest) -> AskResponse:
    # Sync endpoint: FastAPI runs it in a worker thread, so a slow model call doesn't block the server.
    try:
        out = lg_ask(req.question, history=[t.model_dump() for t in req.history])
    except Exception as e:  # model endpoint down, timeout, etc.
        raise HTTPException(status_code=502, detail=f"Agent failed: {type(e).__name__}: {e}") from e
    saved = json.loads(Path(out["trace_file"]).read_text())
    return AskResponse(status=out["status"], answer=out["answer"], sql=out["sql"], columns=out["columns"],
                       rows=out["rows"], usage=out["usage"], run_id=saved["run_id"],
                       trace=saved["events"] if req.include_trace else None)


@app.get("/health")
def health() -> dict:
    db = run_sql("SELECT 1")
    return {"status": "ok" if db.ok else "degraded", "database": "ok" if db.ok else db.error}
