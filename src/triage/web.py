"""Local demo UI: `uv run triage ui` -> http://127.0.0.1:8765

Two screens, both on the real graph and the real scorer:
  Flow      one mail through triage -> check -> review, each field marked against the known answer
  Accuracy  saved eval runs (per field, per mail), and a button that runs a new eval live

State (paused reviews, the running eval) lives in memory: this is a one-person demo server.
"""

import json
import threading
import uuid
from datetime import datetime
from importlib import resources
from pathlib import Path
from statistics import mean
from typing import Any

import openai
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from langgraph.types import Command
from pydantic import BaseModel

from triage.agent import render_mail
from triage.evaluate import EvalReport, run_eval, write_results
from triage.graph import TriagePipeline, apply_decision, build_graph
from triage.schema import GoldCase, TriageResult
from triage.scoring import FIELDS, aggregate, score_case


class ReviewBody(BaseModel):
    action: str
    changes: dict[str, Any] | None = None
    note: str = ""


def _gold_view(case: GoldCase) -> dict:
    gold = case.gold.model_dump()
    gold["items"] = [{"sku": i["sku"], "description": i["description"], "quantity": i["quantity"]}
                     for i in gold["items"]]
    return gold


def _run_view(run) -> dict:
    return {
        "model": run.model, "served_by": run.served_by, "backend": run.backend,
        "latency_s": round(run.latency_s, 2), "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens, "cost_usd": run.cost_usd, "error": run.error,
    }


def _summarise_run(path: Path) -> dict | None:
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    except (OSError, ValueError):
        return None
    if not rows or "scores" not in rows[0]:
        return None
    runs = [r["run"] for r in rows if r.get("run")]
    costs = [r.get("cost_usd") for r in runs]
    summary = aggregate([r["scores"] for r in rows])
    stamp = path.name.split("_", 1)[0]
    try:
        when = datetime.strptime(stamp, "%Y%m%d-%H%M%S").isoformat(timespec="minutes")
    except ValueError:
        when = stamp
    return {
        "name": path.name,
        "when": when,
        "model": runs[0]["model"] if runs else "?",
        "backend": runs[0].get("backend", "api") if runs else "?",
        "mails": len(rows),
        "overall": summary.pop("overall"),
        "fields": summary,
        "cost_usd": None if not costs or any(c is None for c in costs) else round(sum(costs), 4),
        "latency_mean": round(mean(r["latency_s"] for r in runs), 2) if runs else None,
        "latency_max": round(max(r["latency_s"] for r in runs), 2) if runs else None,
        "errors": sum(1 for r in rows if r.get("error")),
    }


def _row_view(row: dict) -> dict:
    run = row.get("run") or {}
    return {
        "mail_id": row["mail_id"],
        "scores": row["scores"],
        "error": row.get("error"),
        "flags": run.get("flags", []),
        "latency_s": run.get("latency_s"),
        "cost_usd": run.get("cost_usd"),
        "gold": row.get("gold"),
        "got": run.get("result"),
    }


def create_app(make_agent, cases: list[GoldCase], results_dir: Path, reviews_path: Path,
               settings: dict) -> FastAPI:
    """make_agent(model) -> agent with .triage(mail); settings are shown in the header."""
    app = FastAPI(title="Mail triage console")
    by_id = {c.mail.id: c for c in cases}
    paused: dict[str, dict] = {}
    lock = threading.Lock()
    live: dict[str, Any] = {"running": False, "done": 0, "total": 0, "rows": [], "file": None,
                            "error": None, "model": None}

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return resources.files("triage").joinpath("ui/index.html").read_text(encoding="utf-8")

    @app.get("/api/info")
    def info() -> dict:
        return {**settings, "mails": len(cases), "fields": list(FIELDS)}

    @app.get("/api/mails")
    def mails() -> list[dict]:
        return [{
            "id": c.mail.id, "sender": c.mail.sender, "subject": c.mail.subject,
            "received_at": c.mail.received_at.isoformat(timespec="minutes"),
            "body": c.mail.body, "note": c.gold.note, "gold_intent": c.gold.intent,
        } for c in cases]

    @app.post("/api/triage/{mail_id}")
    def triage(mail_id: str) -> dict:
        case = by_id.get(mail_id)
        if case is None:
            raise HTTPException(404, f"no mail {mail_id}")
        graph = build_graph(make_agent(settings["model"]), review=True)
        thread = uuid.uuid4().hex
        config = {"configurable": {"thread_id": thread}}
        try:
            state = graph.invoke({"mail": case.mail}, config)
        except openai.APIConnectionError as exc:
            raise HTTPException(502, "SubAPI is not answering. Start it (npm start in the subAPI "
                                     "folder) and try again.") from exc
        except Exception as exc:
            raise HTTPException(502, f"The model call failed: {type(exc).__name__}: {exc}") from exc
        run = graph.get_state(config).values["run"]
        paused[thread] = {"graph": graph, "config": config, "case": case, "run": run}
        flags = state["__interrupt__"][0].value["flags"] if "__interrupt__" in state else []
        return {
            "thread": thread,
            "model_sees": render_mail(case.mail),
            "record": run.result.model_dump() if run.result else None,
            "flags": flags,
            "run": _run_view(run),
            "gold": _gold_view(case),
            "scores": score_case(case, run.result),
        }

    @app.post("/api/review/{thread}")
    def review(thread: str, body: ReviewBody) -> dict:
        held = paused.get(thread)
        if held is None:
            raise HTTPException(404, "this review is no longer open; run triage again")
        answer = body.model_dump()
        try:
            apply_decision(held["run"].result, answer)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        done = held["graph"].invoke(Command(resume=answer), held["config"])
        paused.pop(thread, None)
        decision = done["decision"]
        run, case = held["run"], held["case"]
        final = TriageResult.model_validate(decision["record"]) if decision["record"] else None
        reviews_path.parent.mkdir(parents=True, exist_ok=True)
        with reviews_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "at": datetime.now().isoformat(timespec="seconds"), "mail_id": case.mail.id,
                "model": run.model, "served_by": run.served_by, "backend": run.backend,
                "prompt_version": settings.get("prompt"),
                "agent_record": run.result.model_dump() if run.result else None,
                "flags": done.get("flags", []), "decision": decision, "via": "ui",
            }) + "\n")
        return {"decision": decision, "scores_after": score_case(case, final) if final else None,
                "saved_to": str(reviews_path)}

    @app.get("/api/runs")
    def runs() -> list[dict]:
        files = sorted(results_dir.glob("*.jsonl"), reverse=True) if results_dir.exists() else []
        return [s for f in files if f.name != reviews_path.name and (s := _summarise_run(f))]

    @app.get("/api/runs/{name}")
    def run_detail(name: str) -> dict:
        path = results_dir / name
        if path.parent != results_dir or not path.is_file() or path.suffix != ".jsonl":
            raise HTTPException(404, "no such run")
        summary = _summarise_run(path)
        if summary is None:
            raise HTTPException(404, "not an eval run")
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
        return {"summary": summary, "rows": [_row_view(r) for r in rows]}

    @app.post("/api/eval")
    def start_eval() -> dict:
        with lock:
            if live["running"]:
                raise HTTPException(409, "an eval is already running")
            live.update(running=True, done=0, total=len(cases), rows=[], file=None, error=None,
                        model=settings["model"])
        threading.Thread(target=_eval_worker, daemon=True).start()
        return {"started": True, "total": len(cases)}

    @app.get("/api/eval")
    def eval_status() -> dict:
        with lock:
            return {k: v for k, v in live.items()}

    def _eval_worker() -> None:
        try:
            pipeline = TriagePipeline(make_agent(settings["model"]))
            rows = []
            for case in cases:
                rows.extend(run_eval(pipeline, [case], echo=lambda _: None).rows)
                row = rows[-1]
                with lock:
                    live["done"] = len(rows)
                    live["rows"].append({"mail_id": case.mail.id, "scores": row.scores,
                                         "error": row.error})
            report = EvalReport(pipeline.model, pipeline.effort, pipeline.prompt_version, rows,
                                pipeline.backend)
            path = write_results(report, results_dir)
            with lock:
                live["file"] = path.name
        except Exception as exc:  # shown in the UI; the server keeps running
            with lock:
                live["error"] = f"{type(exc).__name__}: {exc}"
        finally:
            with lock:
                live["running"] = False

    return app
