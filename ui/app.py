"""Local demo page: original email -> masked -> open model -> results, real names put back for display.

    python -m uvicorn ui.app:app --host 127.0.0.1 --port 8800      then open http://127.0.0.1:8800

Runs on this machine only. The lookup table that maps [NAME_1] back to a real name lives in this request's
memory: it is shown on the page (your own input) and never sent to the model or written to disk.
"""

from __future__ import annotations

import glob
import json
import os
from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel

from pipeline.graph import run_load
from pipeline.llm import LocalLLM

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = FastAPI(title="Email pipeline on a local open model")


class Email(BaseModel):
    date: str = ""
    sender: str = ""          # the "from" address
    subject: str = ""
    body: str = ""
    files: list[str] = []


class Thread(BaseModel):
    emails: list[Email]
    keep_skip_threshold: float = 0.9


@app.get("/")
def index():
    return FileResponse(os.path.join(ROOT, "ui", "static", "index.html"))


@app.get("/api/example")
def example():
    d = json.load(open(os.path.join(ROOT, "examples", "load_thread.json"), encoding="utf-8"))
    return {"emails": [{"date": e["date"], "sender": e["from"], "subject": e["subject"], "body": e["body"],
                        "files": e.get("files", [])} for e in d["emails"]]}


@app.get("/api/model")
def model():
    try:
        return {"model": LocalLLM().model_name(), "url": "127.0.0.1 (this machine)"}
    except Exception:
        return {"model": None, "url": "no local model running: start serve/start_model.ps1"}


@app.post("/api/run")
def run(t: Thread):
    """Runs the LangGraph pipeline (pipeline/graph.py): mask -> guard -> keep/skip -> invoice -> intent, then summary."""
    out = run_load([e.model_dump() for e in t.emails], keep_skip_threshold=t.keep_skip_threshold)
    rows = [{"original": r["raw"], "masked": r["masked"], "route": r["route"], "ms": r["ms"],
             **{k: r[k] for k in ("p_skip", "p_invoice", "p_new_load") if k in r}} for r in out["rows"]]
    return {"emails": rows, "summary_masked": out["summary_masked"], "summary_restored": out["summary_restored"],
            "summary_ms": out["summary_ms"], "lookup_table": out["lookup_table"]}


@app.get("/api/results")
def results():
    """The committed aggregate eval results (no email text in them)."""
    files = sorted(glob.glob(os.path.join(ROOT, "evals", "results", "latest-*.md")),
                   key=lambda f: ("gemma" not in f.lower(), f))     # the chosen model's final run first
    return JSONResponse({os.path.basename(f): open(f, encoding="utf-8").read() for f in files})
