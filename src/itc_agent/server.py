"""Local web API + React UI:  uv run itc serve  ->  http://127.0.0.1:8790

The UI is a thin layer: every run goes through the same run_case() as the CLI, so the trace,
result.json and report.md in runs/ are identical. Events are streamed to the browser as they
are written to the trace (Server-Sent Events).
"""

from __future__ import annotations

import asyncio
import json
import threading
import time
import urllib.request
import uuid
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

from .config import CASES_DIR, RESULTS_DIR, ROOT, Settings
from .data import load_case
from .evals import grade
from .runner import run_case

UI_DIST = ROOT / "ui" / "dist"
app = FastAPI(title="ITC Recovery Agent", docs_url="/api/docs", openapi_url="/api/openapi.json")
RUNS: dict[str, dict] = {}


def _case_dir(name: str):
    p = CASES_DIR / name
    if "/" in name or ".." in name or not (p / "case.json").exists():
        raise HTTPException(404, f"Unknown case {name}")
    return p


def _answer(name: str) -> dict | None:
    p = CASES_DIR / name / "answer.json"
    return json.loads(p.read_text()) if p.exists() else None


@app.get("/api/health")
def health() -> dict:
    s = Settings()
    reachable, detail = False, ""
    try:
        with urllib.request.urlopen(s.base_url.rstrip("/") + "/models", timeout=3) as r:
            reachable = r.status == 200
    except Exception as e:  # SubAPI not started, wrong URL, ...
        detail = f"{type(e).__name__}: {e}"
    return {"llm_base_url": s.base_url, "model": s.model, "reachable": reachable, "detail": detail}


@app.get("/api/cases")
def list_cases() -> list[dict]:
    out = []
    for p in sorted(CASES_DIR.iterdir()):
        if not (p / "case.json").exists():
            continue
        c, ans = load_case(p), _answer(p.name)
        planted: dict[str, int] = {}
        for v in (ans or {}).get("rows", {}).values():
            if v["category"] != "MATCHED":
                planted[v["category"]] = planted.get(v["category"], 0) + 1
        out.append(
            {
                "name": c.name,
                "client_name": c.client_name,
                "period": c.period,
                "books": len(c.books),
                "gstr2b": len(c.gstr2b),
                "gstr2b_next": len(c.gstr2b_next),
                "tests": (ans or {}).get("tests", ""),
                "planted": planted,
            }
        )
    return out


@app.get("/api/cases/{name}")
def case_detail(name: str) -> dict:
    c = load_case(_case_dir(name))
    return {
        "name": c.name,
        "client_name": c.client_name,
        "client_gstin": c.client_gstin,
        "period": c.period,
        "tests": (_answer(name) or {}).get("tests", ""),
        "books": [r.model_dump(mode="json") for r in c.books],
        "gstr2b": [r.model_dump(mode="json") for r in c.gstr2b],
        "gstr2b_next": [r.model_dump(mode="json") for r in c.gstr2b_next],
        "suppliers": [s.model_dump() for s in c.suppliers.values()],
    }


class RunRequest(BaseModel):
    case: str = "case_00"
    engine: Literal["graph", "raw", "rules"] = "graph"
    model: str | None = None


@app.post("/api/runs")
def start_run(req: RunRequest) -> dict:
    _case_dir(req.case)
    if any(r["status"] == "running" for r in RUNS.values()):
        raise HTTPException(409, "A run is already in progress. Wait for it to finish.")
    run_id = uuid.uuid4().hex[:12]
    rec = {"id": run_id, "status": "running", "events": [], "result": None, "grade": None, "error": None, "started": time.time(), **req.model_dump()}
    RUNS[run_id] = rec

    def work() -> None:
        try:
            result = run_case(req.case, engine=req.engine, model=req.model, quiet=True, on_event=rec["events"].append)
            ans = _answer(req.case)
            rec["grade"] = grade(result, ans) if ans else None
            rec["result"] = result
            rec["status"] = "done"
        except BaseException as e:  # noqa: BLE001 - report anything, including SystemExit from the runner
            rec["error"] = f"{type(e).__name__}: {e}"
            rec["status"] = "error"

    threading.Thread(target=work, daemon=True).start()
    return {"run_id": run_id}


@app.get("/api/runs/{run_id}/events")
async def run_events(run_id: str) -> StreamingResponse:
    rec = RUNS.get(run_id)
    if rec is None:
        raise HTTPException(404, "Unknown run")

    async def stream():
        i = 0
        while True:
            events = rec["events"]
            while i < len(events):
                yield f"data: {json.dumps(events[i], ensure_ascii=False, default=str)}\n\n"
                i += 1
            if rec["status"] != "running" and i >= len(rec["events"]):
                done = {k: rec[k] for k in ("status", "result", "grade", "error")}
                yield f"event: done\ndata: {json.dumps(done, ensure_ascii=False, default=str)}\n\n"
                return
            await asyncio.sleep(0.15)

    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/evals")
def evals() -> list[dict]:
    out = []
    for f in sorted(RESULTS_DIR.glob("latest_*.json")):
        d = json.loads(f.read_text())
        out.append(
            {
                "label": f.stem.removeprefix("latest_"),
                "overall": d["overall"],
                "cases": [
                    {"case": c["case"], "passed": c["passed"], "row_accuracy": c["row_accuracy"], "checks": c.get("checks", {}), "metrics": c.get("metrics", {})}
                    for c in d["cases"]
                ],
            }
        )
    return out


@app.get("/{path:path}", include_in_schema=False)
def ui(path: str):
    if not (UI_DIST / "index.html").exists():
        return HTMLResponse(
            "<h2>UI not built yet</h2><p>Run <code>cd ui && npm install && npm run build</code>, then reload. "
            "The API is up: <a href='/api/docs'>/api/docs</a></p>"
        )
    f = (UI_DIST / path).resolve()
    if path and f.is_file() and UI_DIST.resolve() in f.parents:
        return FileResponse(f)
    return FileResponse(UI_DIST / "index.html")


def serve(host: str = "127.0.0.1", port: int = 8790) -> None:
    import uvicorn

    print(f"ITC Recovery Agent UI → http://{host}:{port}   (API docs: http://{host}:{port}/api/docs)")
    uvicorn.run(app, host=host, port=port, log_level="warning")
