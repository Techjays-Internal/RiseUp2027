"""Local web UI for Sherlog: connect a log file, ask in plain English, watch the investigation, read the report.

Standard library only (no web framework to install or keep up to date). Binds to localhost, read-only:
it opens the log path you give it and never writes to it. One job at a time is the expected use; the log store
is thread-safe so more would not corrupt anything.
"""
from __future__ import annotations

import json
import os
import pathlib
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable

from agent.engine import DEFAULT_MODEL, investigate
from agent.loop import MAX_STEPS
from agent.schemas import InvestigationReport, Period, ReportBody, Verdict
from agent.store import LogFileError, LogStore, open_logs, parse_time
from agent.timewindow import Window, resolve_window
from agent.trace import TRACES, Trace
from agent.webui import runs as runs_mod
from agent.webui.runs import RunStore

HERE = pathlib.Path(__file__).resolve().parent
MAX_ROWS = int(os.environ.get("SHERLOG_UI_MAX_ROWS", "500000"))
MAX_BODY = 64 * 1024


def describe_event(ev: dict) -> dict | None:
    """One trace event -> a line of progress a non-engineer can follow. None = not worth showing."""
    if ev["type"] == "tool_call":
        try:
            a = json.loads(ev.get("arguments") or "{}")
        except ValueError:
            a = {}
        t = ev["tool"]
        if t == "log_stats":
            text = "Reading traffic stats: volume, top IPs, error rates"
        elif t == "match_signatures":
            text = "Scanning for attack patterns" + (f" from {a['ip']}" if a.get("ip") else " across the window")
        elif t == "decode_payload":
            text = "Decoding an obfuscated payload"
        elif t == "query_logs":
            bits = [f"{k.replace('_', ' ')} {a[k]}" for k in ("ip", "path_contains", "method", "status") if a.get(k)]
            text = "Looking at requests" + (": " + ", ".join(bits) if bits else "")
        else:
            text = f"Running {t}"
        return {"kind": "tool", "text": text, "error": bool(ev.get("error")), "ms": ev.get("latency_ms")}
    if ev["type"] == "model_call" and not ev.get("tool_calls"):
        return {"kind": "think", "text": "Writing the report"}
    if ev["type"] == "retry":
        return {"kind": "think", "text": "Connection dropped, retrying"}
    return None


class App:
    """State shared by all requests: the connected logs and the running/finished jobs."""

    def __init__(self, *, model: Any = None, engine: str = "pydantic_ai", max_steps: int = MAX_STEPS,
                 llm: Callable[..., Window | None] | None = None, trace_dir: pathlib.Path | None = None,
                 memory: Any = None, actions: Any = None, runs_dir: pathlib.Path | None = None,
                 results_dir: pathlib.Path | None = None):
        self.runs = RunStore(runs_dir)   # one record per chat run (state/runs/ from the CLI; memory-only if None)
        self.results_dir = results_dir if results_dir is not None else runs_mod.DEFAULT_RESULTS_DIR
        self.model, self.engine, self.max_steps, self.llm, self.trace_dir = model, engine, max_steps, llm, trace_dir
        self.actions = actions   # PendingActions or None: proposals are filed for human review, never applied
        self.memory = memory   # CampaignMemory or None (tests and eval runs pass none)
        self.store: LogStore | None = None
        self.path: str | None = None
        self.summary: dict | None = None
        self.jobs: dict[str, dict] = {}
        self.lock = threading.Lock()

    # -- connect ---------------------------------------------------------------------------------------------
    def connect(self, path: str) -> dict:
        if not path or not path.strip():
            raise LogFileError("enter the path to a .parquet or .csv log file (or a folder of them)")
        store = open_logs(path)
        summary = store.summary()
        self.store, self.path, self.summary = store, path.strip(), summary
        self.jobs.clear()
        return {"path": self.path, **summary}

    # -- ask -------------------------------------------------------------------------------------------------
    def ask(self, message: str) -> dict:
        if self.store is None or self.summary is None:
            raise LogFileError("connect a log file first")
        message = (message or "").strip()[:500]
        if not message:
            raise LogFileError("type a question, e.g. 'how is my last 6 hours looking?'")
        lo, hi = parse_time(self.summary["start"]), parse_time(self.summary["end"])
        w = resolve_window(message, lo, hi, llm=self.llm)
        if w.clarify:
            return {"clarify": w.clarify}
        n = self.store.one("SELECT count(*) FROM requests WHERE ts >= ? AND ts <= ?", [w.start, w.end])[0]
        win = {"start": w.start.isoformat(), "end": w.end.isoformat(), "note": w.note, "rows": n}
        if n > MAX_ROWS:
            return {"clarify": f"That window has {n:,} requests, more than the {MAX_ROWS:,} I will take in one go. "
                               "Try a shorter range, e.g. 'last 6 hours'."}
        job_id = uuid.uuid4().hex[:10]
        job = {"id": job_id, "status": "running", "window": win, "trace": None, "result": None, "error": None,
               "question": message, "started_at": runs_mod.now_iso(), "path": self.path, "stop_reason": None}
        self.jobs[job_id] = job
        if n == 0:
            job["status"], job["result"] = "done", self._empty(w)
            self._save_run(job)
        else:
            threading.Thread(target=self._run, args=(job, w), daemon=True).start()
        return {"job": job_id, "window": win}

    def _empty(self, w: Window) -> dict:
        body = ReportBody(verdict=Verdict.unclear, summary="There are no requests in this time window, so there is "
                          "nothing to investigate. Try a different range.")
        rep = InvestigationReport(**body.model_dump(), period=Period(start=w.start, end=w.end), incomplete=False)
        return {"report": rep.model_dump(mode="json"), "run": {"steps": 0, "tokens": 0, "cost_usd": 0.0, "seconds": 0}}

    def _run(self, job: dict, w: Window) -> None:
        trace = Trace(directory=self.trace_dir)
        job["trace"] = trace
        try:
            report, run, trace = investigate(Period(start=w.start, end=w.end), self.store, model=self.model,
                                             trace=trace, max_steps=self.max_steps, engine=self.engine, memory=self.memory,
                                             actions=self.actions)
            if run.report is None:
                errs = [e["error"] for e in trace.events if e["type"] == "error"]
                job["error"] = errs[-1] if errs else f"the investigation did not finish ({run.stop_reason})"
                job["status"] = "error"
            else:
                job["result"] = {"report": report.model_dump(mode="json"),
                                 "run": {"steps": run.steps, "tokens": run.input_tokens + run.output_tokens,
                                         "cost_usd": run.cost_usd, "seconds": round(run.latency_ms / 1000, 1)}}
                job["status"] = "done"
            job["stop_reason"] = run.stop_reason
        except Exception as e:  # never leave the page spinning
            job["error"], job["status"] = f"{type(e).__name__}: {str(e)[:300]}", "error"
        finally:
            self._save_run(job)

    def model_name(self) -> str:
        return str(self.model or os.environ.get("SHERLOG_MODEL", DEFAULT_MODEL))

    def _save_run(self, job: dict) -> None:
        """Persist the run so the Runs menu can show it later. Never lets a storage problem fail the chat."""
        res = job.get("result") or {}
        trace = job.get("trace")
        try:
            self.runs.save({"id": job["id"], "question": job.get("question"), "started_at": job.get("started_at"),
                            "finished_at": runs_mod.now_iso(), "status": job["status"], "error": job.get("error"),
                            "window": job["window"], "engine": self.engine, "model": self.model_name(),
                            "max_steps": self.max_steps, "stop_reason": job.get("stop_reason"),
                            "report": res.get("report"), "run": res.get("run"), "logs": job.get("path"),
                            "trace_id": trace.run_id if trace else None})
        except Exception:
            pass

    # -- runs menu -------------------------------------------------------------------------------------------
    def run_detail(self, run_id: str) -> dict:
        rec = self.runs.get(run_id)
        if rec is None:
            raise LogFileError("unknown run")
        events = RunStore.read_trace(self.trace_dir or TRACES, rec.get("trace_id"))
        run = rec.get("run") or {}
        demo = None
        if rec.get("report") and runs_mod.is_demo(rec.get("logs")) and (rec.get("window") or {}).get("rows"):
            try:
                demo = runs_mod.score_demo(rec["report"], rec["window"], json.loads(runs_mod.DEMO_KEY.read_text()))
            except (OSError, ValueError, KeyError):
                demo = None
        return {**rec, "events": events or [], "trace_missing": events is None,
                "guards": RunStore.guards(events or []), "harness": runs_mod.harness_info(self),
                "compare": {"this_run": {"engine": rec.get("engine"), "steps": run.get("steps"),
                                         "cost_usd": run.get("cost_usd"), "seconds": run.get("seconds")},
                            "golden": runs_mod.golden_summary(self.results_dir), "demo": demo}}

    def poll(self, job_id: str, since: int) -> dict:
        job = self.jobs.get(job_id)
        if job is None:
            raise LogFileError("unknown job")
        trace = job["trace"]
        steps = [d for d in (describe_event(e) for e in list(trace.events)) if d] if trace else []
        out = {"status": job["status"], "window": job["window"], "events": steps[since:], "next": len(steps)}
        if job["status"] == "done":
            out.update(job["result"])
        if job["status"] == "error":
            out["error"] = job["error"]
        return out


class Handler(BaseHTTPRequestHandler):
    app: App

    def log_message(self, *a):  # quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, obj: Any) -> None:
        self._send(code, json.dumps(obj, default=str).encode(), "application/json")

    def _host_ok(self) -> bool:  # blocks DNS-rebinding: only answer to localhost names
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].strip("[]").lower()
        return host in ("localhost", "127.0.0.1", "::1")

    def do_GET(self):  # noqa: N802
        if not self._host_ok():
            return self._json(403, {"error": "forbidden host"})
        path, _, query = self.path.partition("?")
        if path in ("/", "/index.html"):
            return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/api/jobs/"):
            since = int(dict(p.split("=", 1) for p in query.split("&") if "=" in p).get("since", 0) or 0)
            try:
                return self._json(200, self.app.poll(path.rsplit("/", 1)[1], since))
            except LogFileError as e:
                return self._json(404, {"error": str(e)})
        if path == "/api/runs":
            return self._json(200, {"runs": self.app.runs.list()})
        if path.startswith("/api/runs/"):
            try:
                return self._json(200, self.app.run_detail(path[len("/api/runs/"):]))
            except LogFileError as e:
                return self._json(404, {"error": str(e)})
        if path == "/api/harness":
            return self._json(200, runs_mod.harness_info(self.app))
        if path == "/api/state":
            return self._json(200, {"connected": self.app.summary is not None, "path": self.app.path,
                                    "summary": self.app.summary})
        self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        if not self._host_ok():
            return self._json(403, {"error": "forbidden host"})
        if "application/json" not in (self.headers.get("Content-Type") or ""):
            return self._json(415, {"error": "send JSON"})
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            return self._json(413, {"error": "request too large"})
        try:
            data = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/api/connect":
                return self._json(200, self.app.connect(str(data.get("path", ""))))
            if self.path == "/api/ask":
                return self._json(200, self.app.ask(str(data.get("message", ""))))
        except LogFileError as e:
            return self._json(400, {"error": str(e)})
        except ValueError:
            return self._json(400, {"error": "invalid JSON"})
        except Exception as e:
            return self._json(500, {"error": f"{type(e).__name__}: {str(e)[:200]}"})
        self._json(404, {"error": "not found"})


def create_server(host: str = "127.0.0.1", port: int = 8765, **app_kwargs) -> ThreadingHTTPServer:
    app = App(**app_kwargs)
    handler = type("BoundHandler", (Handler,), {"app": app})
    srv = ThreadingHTTPServer((host, port), handler)
    srv.app = app  # type: ignore[attr-defined]
    return srv


def serve(host: str = "127.0.0.1", port: int = 8765, logs: str | None = None, open_browser: bool = True,
          **app_kwargs) -> int:
    srv = create_server(host, port, **app_kwargs)
    if logs:
        try:
            s = srv.app.connect(logs)  # type: ignore[attr-defined]
            print(f"connected: {logs} ({s['rows']:,} rows)")
        except LogFileError as e:
            print(f"warning: could not connect {logs}: {e}")
    url = f"http://{host}:{srv.server_address[1]}/"
    print(f"Sherlog UI: {url}   (Ctrl+C to stop)")
    if open_browser:
        import webbrowser
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
