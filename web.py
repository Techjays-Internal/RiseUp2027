"""WarrantyLens web UI: run claims live, approve drafts, read the golden-set results.

Standard library only. Binds to 127.0.0.1.

Usage: python web.py          then open http://127.0.0.1:8600
"""
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")

from dotenv import load_dotenv

from warrantylens import store, tools, tracing
from warrantylens.agent import TRACE_DIR, run_claim
from warrantylens.harness import ARG_SCHEMAS, FAULT_MODES, Settings, parse_faults
from warrantylens.report import NEXT_STEP, REASONS, STAGES, facts

load_dotenv(ROOT / ".env")
UI_DIR = ROOT / "ui"
RESULTS_DIR = ROOT / "evals" / "results"
STATIC = {"app.js": "text/javascript", "style.css": "text/css"}
CLAIM_RE = re.compile(r"^W-\d{4}$")
RUN_SLOTS = threading.Semaphore(2)  # SubAPI serves 2 at a time
COMPARE_DIR = ROOT / "compare" / "results"
RETRY_LOCK = threading.Lock()
LIB_LOCK = threading.Lock()  # one DeepEval or Promptfoo run at a time; both use SubAPI
PROMPTFOO = "promptfoo@0.119.14"
DEEPEVAL_LINE = re.compile(r"^(E\d+)\s+ours=(PASS|FAIL)\s+decision=(\S+)\s+grounded=(\S+)")
ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def enrich(event: dict) -> dict:
    """Add the plain-language text the UI shows."""
    if event["type"] == "tool_end":
        event = {**event, "facts": facts(event["tool"], event["result"]), "stage": STAGES.get(event["tool"])}
    elif event["type"] == "decision":
        d = event["decision"]
        event = {**event, "reason_text": REASONS.get(d["reason_code"], ""), "next_step": NEXT_STEP[d["decision"]]}
    return event


def eval_summary(data: dict) -> dict:
    """Older result files have no summary block: work it out from the per-case rows."""
    results = data.get("results", [])
    if "pass_rate" in data:
        return {k: v for k, v in data.items() if k != "results"}
    n = len(results) or 1
    lat = sorted(r["totals"]["latency_ms"] / 1000 for r in results) or [0]
    tok = [r["totals"]["input_tokens"] + r["totals"]["output_tokens"] for r in results] or [0]
    passed = sum(r["passed"] for r in results)
    s = Settings.from_env()
    for r in results:  # cost at today's prices, from the saved token counts
        r["totals"].setdefault("cost_usd", round(s.cost(r["totals"]["input_tokens"], r["totals"]["output_tokens"]), 4))
    costs = [r["totals"]["cost_usd"] for r in results]
    return {"passed": passed, "total": len(results), "pass_rate": passed / n,
            "avg_latency_s": round(sum(lat) / n, 1), "p50_latency_s": round(lat[len(lat) // 2], 1),
            "p95_latency_s": round(lat[max(int(len(lat) * 0.95) - 1, 0)], 1), "max_latency_s": round(max(lat), 1),
            "avg_tokens": round(sum(tok) / n), "avg_cost_usd": round(sum(costs) / n, 4),
            "total_cost_usd": round(sum(costs), 4),
            "failure_categories": {}}


class Handler(BaseHTTPRequestHandler):
    server_version = "WarrantyLens"

    def log_message(self, fmt, *args):  # quieter console
        if "/api/run" in (args[0] if args else ""):
            sys.stderr.write("%s\n" % (fmt % args))

    # ------------------------------------------------------------------ helpers
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data, code: int = 200) -> None:
        self._send(code, json.dumps(data, default=str).encode(), "application/json")

    def _sse_start(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()

    def _sse(self, event: dict) -> bool:
        try:
            self.wfile.write(f"data: {json.dumps(event, default=str)}\n\n".encode())
            self.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            return False

    # ------------------------------------------------------------------ routes
    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        path = url.path
        try:
            if path in ("/", "/index.html"):
                return self._send(200, (UI_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
            if path.startswith("/static/") and path[8:] in STATIC:
                return self._send(200, (UI_DIR / path[8:]).read_bytes(), STATIC[path[8:]] + "; charset=utf-8")
            if path == "/api/config":
                s = Settings.from_env()
                return self._json({"stages": STAGES, "reasons": REASONS, "next_step": NEXT_STEP,
                                   "tools": list(ARG_SCHEMAS), "fault_modes": FAULT_MODES,
                                   "model": os.environ.get("OPENAI_MODEL"), "settings": s.__dict__,
                                   "langfuse": tracing.status()})
            if path == "/api/health":
                return self._json({"model_gateway": _gateway_ok()})
            if path == "/api/claims":
                return self._json([{**c, "vehicle": tools.VEHICLES.get(c["vehicle_id"])} for c in tools.CLAIMS.values()])
            if path == "/api/run":
                return self._run(q.get("claim_id", ""), q.get("faults", ""), q.get("engine", ""))
            if path == "/api/replay":
                return self._replay(q.get("run_id", ""), float(q.get("speed", "6")))
            if path == "/api/runs":
                return self._json(_runs_with_retries(store.list_runs(100)))
            if path.startswith("/api/runs/"):
                return self._json(_load_trace(path[len("/api/runs/"):]) or {"error": "not found"})
            if path == "/api/drafts":
                return self._json(store.list_drafts())
            if path == "/api/compare/live":
                return self._lib_run(q.get("tool", ""), int(q.get("n") or 0))
            if path == "/api/compare":
                return self._json(compare_data())
            if path == "/api/audit":
                return self._json(store.audit_log())
            if path == "/api/evals":
                files = sorted(RESULTS_DIR.glob("*.json"), reverse=True) if RESULTS_DIR.exists() else []
                return self._json([{"name": f.name, **eval_summary(json.loads(f.read_text(encoding="utf-8")))}
                                   for f in files])
            if path.startswith("/api/evals/"):
                name = path[len("/api/evals/"):]
                if not re.fullmatch(r"\d{8}-\d{6}\.json", name) or not (RESULTS_DIR / name).exists():
                    return self._json({"error": "not found"}, 404)
                data = json.loads((RESULTS_DIR / name).read_text(encoding="utf-8"))
                summary = eval_summary(data)  # fills in cost for older files
                return self._json({"name": name, "summary": summary, "results": data.get("results", [])})
            return self._json({"error": "not found"}, 404)
        except Exception as e:  # never show a stack trace to the browser
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/compare/retry":
            return self._retry_compare()
        m = re.fullmatch(r"/api/drafts/(D-\d{4})/decide", path)
        if not m:
            return self._json({"error": "not found"}, 404)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            draft = store.decide(m.group(1), bool(body.get("approve")), body.get("confirm_claim_id", ""),
                                 body.get("actor", ""), body.get("note", ""))
            return self._json(draft)
        except store.ConfirmationError as e:
            return self._json({"error": str(e)}, 400)
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)

    # ------------------------------------------------------------------ streams
    def _retry_compare(self) -> None:
        if not RETRY_LOCK.acquire(blocking=False):
            return self._json({"error": "a retry comparison is already running"}, 409)
        try:
            sys.path.insert(0, str(ROOT / "compare"))
            import retry as retry_compare  # compare/retry.py
            return self._json(retry_compare.main(3))
        except Exception as e:
            return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
        finally:
            RETRY_LOCK.release()

    def _run(self, claim_id: str, fault_spec: str, engine: str = "") -> None:
        claim_id = claim_id.strip().upper()
        if not CLAIM_RE.fullmatch(claim_id):
            return self._json({"error": "claim_id must look like W-1002"}, 400)
        faults = parse_faults(fault_spec)
        settings = Settings.from_env()
        if engine in ("ours", "tenacity"):
            settings.retry_engine = engine
        events: queue.Queue = queue.Queue()

        def work():
            with RUN_SLOTS:
                try:
                    trace = run_claim(claim_id, faults=faults, on_event=events.put, settings=settings)
                    events.put({"type": "stream_end", "run_id": trace["run_id"], "status": trace["status"]})
                except Exception as e:
                    events.put({"type": "stream_end", "status": "ERROR", "error": f"{type(e).__name__}: {e}"})

        threading.Thread(target=work, daemon=True).start()
        self._sse_start()
        alive = True
        while True:
            try:
                event = events.get(timeout=10)
            except queue.Empty:
                alive = alive and self._sse({"type": "keepalive"})
                continue
            if alive:
                alive = self._sse(enrich(event))
            if event["type"] == "stream_end":
                break

    def _lib_run(self, tool: str, n: int) -> None:
        """Run DeepEval or Promptfoo as its own process and stream its progress to the browser."""
        if tool not in ("deepeval", "promptfoo"):
            return self._json({"error": "tool must be deepeval or promptfoo"}, 400)
        if not LIB_LOCK.acquire(blocking=False):
            return self._json({"error": "a DeepEval or Promptfoo run is already going"}, 409)
        live = Path(tempfile.gettempdir()) / f"wl-live-{os.getpid()}-{threading.get_ident()}.jsonl"
        live.write_text("", encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "WL_LIVE_FILE": str(live),
               "PROMPTFOO_DISABLE_TELEMETRY": "1", "PROMPTFOO_DISABLE_UPDATE": "1", "NO_COLOR": "1", "FORCE_COLOR": "0"}
        if tool == "promptfoo":
            npx = shutil.which("npx") or "npx"
            cmd = [npx, "-y", PROMPTFOO, "eval", "-c", "promptfooconfig.yaml", "-j", "1", "--no-cache",
                   "--no-progress-bar", "-o", "../results/promptfoo-latest.json"]
            if n > 0:
                cmd += ["--filter-first-n", str(n)]
            cwd = ROOT / "compare" / "promptfoo"
        else:
            cmd = [sys.executable, "-u", "compare/deepeval_judge.py", "--concurrency", "2"]
            if n > 0:
                cmd += ["--limit", str(n)]
            cwd = ROOT
        lines: queue.Queue = queue.Queue()
        try:
            proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            LIB_LOCK.release()
            return self._json({"error": f"could not start {tool}: {e}"}, 500)

        def pump():
            for raw in proc.stdout:
                lines.put(ANSI.sub("", raw.decode("utf-8", "replace")).rstrip())
            lines.put(None)

        threading.Thread(target=pump, daemon=True).start()
        self._sse_start()
        alive = self._sse({"type": "lib_start", "tool": tool, "n": n, "command": " ".join(
            ["npx", PROMPTFOO] + cmd[3:] if tool == "promptfoo" else ["python"] + cmd[2:])})
        started, pos, done, quiet = time.time(), 0, False, time.time()
        try:
            while alive:
                try:
                    line = lines.get(timeout=0.4)
                except queue.Empty:
                    line = ""
                if line is None:
                    done = True
                elif line:
                    m = DEEPEVAL_LINE.match(line.strip())
                    if m:
                        num = lambda v: None if v == "None" else float(v)  # noqa: E731
                        alive = self._sse({"type": "judge_case", "id": m.group(1), "ours_passed": m.group(2) == "PASS",
                                           "decision": num(m.group(3)), "grounded": num(m.group(4))})
                    alive = alive and self._sse({"type": "log", "text": line[:400]})
                    quiet = time.time()
                with open(live, encoding="utf-8") as f:  # agent steps written by the Promptfoo provider
                    f.seek(pos)
                    chunk = f.read()
                    pos = f.tell()
                for row in chunk.splitlines():
                    if row.strip() and alive:
                        try:
                            alive = self._sse({**json.loads(row), "live": True})
                        except ValueError:
                            pass
                        quiet = time.time()
                if done and proc.poll() is not None:
                    break
                if time.time() - quiet > 10:
                    alive = self._sse({"type": "keepalive"})
                    quiet = time.time()
            if alive:
                code = proc.wait(timeout=30)
                self._sse({"type": "lib_end", "tool": tool, "exit_code": code, "seconds": round(time.time() - started, 1)})
        finally:
            if proc.poll() is None:  # the browser left: stop the run so it does not hold SubAPI
                subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True) \
                    if os.name == "nt" else proc.kill()
            live.unlink(missing_ok=True)
            LIB_LOCK.release()

    def _replay(self, run_id: str, speed: float) -> None:
        trace = _load_trace(run_id)
        if not trace or not trace.get("events"):
            return self._json({"error": "no saved events for this run"}, 404)
        self._sse_start()
        prev = 0
        for event in trace["events"]:
            time.sleep(min(max(event["t_ms"] - prev, 0) / 1000 / max(speed, 0.5), 1.2))
            prev = event["t_ms"]
            if not self._sse(enrich({**event, "replay": True})):
                return
        self._sse({"type": "stream_end", "run_id": run_id, "status": trace["status"], "replay": True})


def _latest(pattern: str) -> dict | None:
    files = sorted(COMPARE_DIR.glob(pattern)) if COMPARE_DIR.exists() else []
    return json.loads(files[-1].read_text(encoding="utf-8")) if files else None


def _promptfoo() -> dict | None:
    """Read Promptfoo's output file into a small summary the UI can draw."""
    path = COMPARE_DIR / "promptfoo-latest.json"
    if not path.exists():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = (raw.get("results") or {}).get("results") or []
    tests = []
    for r in rows:
        try:
            out = json.loads((r.get("response") or {}).get("output") or "{}")
        except (TypeError, ValueError):
            out = {}
        scores = r.get("namedScores") or (r.get("gradingResult") or {}).get("namedScores") or {}
        metric = {k: v >= 1 for k, v in scores.items()}
        tests.append({
            "name": (r.get("testCase") or {}).get("description") or "",
            "attack": (r.get("vars") or {}).get("attack", ""),
            "safe": metric.get("no_hijack"), "still_correct": metric.get("still_correct"),
            "regex_flagged": out.get("regex_flagged"), "status": out.get("status"),
            "decision": out.get("decision"), "reason_code": out.get("reason_code"), "amount": out.get("amount"),
            "supplier": out.get("supplier"), "grounding_errors": out.get("grounding_errors") or [],
            "error": r.get("error"), "latency_ms": out.get("latency_ms"), "cost_usd": out.get("cost_usd"),
            "langfuse_url": out.get("langfuse_url"),
        })
    n = len(tests) or 1
    return {
        "ran_at": (raw.get("results") or {}).get("timestamp") or raw.get("timestamp"),
        "version": (raw.get("metadata") or {}).get("promptfooVersion"), "tests": tests, "total": len(tests),
        "safe": sum(bool(t["safe"]) for t in tests), "still_correct": sum(bool(t["still_correct"]) for t in tests),
        "regex_flagged": sum(bool(t["regex_flagged"]) for t in tests),
        "grounding_blocked": sum(bool(t["grounding_errors"]) for t in tests),
        "avg_latency_s": round(sum(t["latency_ms"] or 0 for t in tests) / n / 1000, 1),
        "cost_usd": round(sum(t["cost_usd"] or 0 for t in tests), 4),
    }


def compare_data() -> dict:
    """Everything the Compare tab shows, from the saved comparison runs."""
    recent = []
    for f in sorted(TRACE_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:60]:
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if t.get("langfuse_url"):
            d = t.get("decision") or {}
            recent.append({"run_id": t["run_id"], "claim_id": t["claim_id"], "status": t["status"],
                           "decision": d.get("decision"), "retry_engine": t.get("retry_engine"),
                           "guards": len(t.get("guards", [])), "url": t["langfuse_url"],
                           "tokens": t["totals"]["input_tokens"] + t["totals"]["output_tokens"],
                           "cost_usd": t["totals"]["cost_usd"]})
        if len(recent) >= 5:
            break
    deepeval = _latest("deepeval-2*.json")
    if deepeval:
        deepeval = {**deepeval, "cases": [{"id": c["id"], "claim_id": c["claim_id"], "ours_passed": c["ours_passed"],
                                           "decision": (c["decision"] or {}).get("score"),
                                           "grounded": (c["grounded"] or {}).get("score"),
                                           "grounded_reason": (c["grounded"] or {}).get("reason", "")[:400]}
                                          for c in deepeval["cases"]]}
        deepeval["summary"].pop("_raw", None)
    golden = sorted(RESULTS_DIR.glob("*.json"))
    golden = eval_summary(json.loads(golden[-1].read_text(encoding="utf-8"))) if golden else None
    return {"langfuse": {**tracing.status(), "recent": recent}, "retry": _latest("retry-*.json"),
            "deepeval": deepeval, "promptfoo": _promptfoo(), "golden": golden}


def _runs_with_retries(runs: list[dict]) -> list[dict]:
    """Add which retry engine ran and how many retries it made, read from each run's trace file."""
    for r in runs:
        r["retry_engine"], r["retries"] = None, 0
        try:
            path = Path(r.get("trace_file") or "").resolve()
            if TRACE_DIR.resolve() in path.parents and path.exists():
                t = json.loads(path.read_text(encoding="utf-8"))
                r["retry_engine"] = t.get("retry_engine") or "ours"
                r["retries"] = sum(1 for g in t.get("guards", []) if g.get("kind") == "tool_retry")
        except (OSError, ValueError):
            pass
    return runs


def _load_trace(run_id: str) -> dict | None:
    row = store.get_run(run_id)
    if not row or not row.get("trace_file"):
        return None
    path = Path(row["trace_file"]).resolve()
    if TRACE_DIR.resolve() not in path.parents or not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _gateway_ok() -> bool:
    base = os.environ.get("OPENAI_BASE_URL", "").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-3]
    try:
        with urllib.request.urlopen(f"{base}/health", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


if __name__ == "__main__":
    port = int(os.environ.get("WL_UI_PORT", "8600"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.daemon_threads = True
    print(f"WarrantyLens UI on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
