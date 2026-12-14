"""Demo Studio — a local web page that presents the Change Request Agent and runs it live.

    uv run python demo/server.py            # then open http://127.0.0.1:8000

Runs the real agent in-process on a throwaway copy of the demo app (CRA_APP_DIR, default /tmp/cra-demo).
The developer's y/N gate becomes Approve / Reject buttons in the page. Standard library only.
Local use only: it binds to 127.0.0.1 and runs commands on this machine.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)
os.environ.setdefault("CRA_APP_DIR", "/tmp/cra-demo")

from agent.cli import call_meta, run as run_engine  # noqa: E402
from agent.config import load_settings  # noqa: E402
from agent.prompts import ASK_SYSTEM, RECORD_SYSTEM, record_user  # noqa: E402
from agent.tools import Toolbox, always_no, always_yes  # noqa: E402
from agent.trace import Tracer  # noqa: E402

SOURCE_APP = ROOT / "demo_app"
CALLS = ROOT / "data" / "calls"
RUNS = ROOT / "runs"
RESULTS = ROOT / "evals" / "results"
FLUTTER_PORT = 8081
RESET_FILES = ["lib/l10n/app_en.arb", "lib/l10n/app_es.arb", "lib/main.dart", "decisions/decisions.jsonl"]


def app_dir() -> Path:
    return Path(os.environ["CRA_APP_DIR"])


# ---------- demo copy ----------------------------------------------------------------------------

def reset_copy() -> dict:
    """Bring the copy back to the committed demo app. Overwrites files in place so a running Flutter
    server keeps working; creates the copy on first use."""
    dst = app_dir()
    if not dst.exists():
        shutil.copytree(SOURCE_APP, dst, ignore=shutil.ignore_patterns("build", ".dart_tool"))
    else:
        for rel in RESET_FILES:
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(SOURCE_APP / rel, dst / rel)
    return {"ok": True, "app_dir": str(dst), "decisions": len(read_log())}


def read_log() -> list[dict]:
    p = app_dir() / "decisions" / "decisions.jsonl"
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_arb(base: Path, locale: str) -> dict:
    p = base / "lib" / "l10n" / f"app_{locale}.arb"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def arb_changes() -> list[dict]:
    out = []
    for loc in ("en", "es"):
        before, after = read_arb(SOURCE_APP, loc), read_arb(app_dir(), loc)
        for k, v in after.items():
            if k.startswith("@") or before.get(k) == v:
                continue
            out.append({"locale": loc, "key": k, "before": before.get(k), "after": v})
    return out


# ---------- runs (record / ask) ------------------------------------------------------------------

RUNS_STATE: dict[str, dict] = {}
RUN_LOCK = threading.Lock()


def read_trace(path: str | Path | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    return [json.loads(l) for l in Path(path).read_text(encoding="utf-8").splitlines() if l.strip()]


def start_run(body: dict) -> dict:
    if not RUN_LOCK.acquire(blocking=False):
        return {"error": "Another run is still going. Wait for it to finish."}
    rid = uuid.uuid4().hex[:8]
    st = {"id": rid, "mode": body.get("mode", "record"), "status": "running", "pending": None,
          "output": None, "error": None, "trace": None, "started": time.time(), "_event": threading.Event(),
          "_decision": False}
    RUNS_STATE[rid] = st

    def web_confirmer(p: dict) -> bool:
        st["pending"] = {k: p.get(k) for k in ("key", "old", "new_text", "reason", "requested_by",
                                                 "confirmed_by", "status", "reverts", "source_quote")}
        st["status"] = "waiting"
        st["_event"].clear()
        got = st["_event"].wait(timeout=600)
        st["pending"], st["status"] = None, "running"
        return bool(got and st["_decision"])

    def work():
        try:
            s = load_settings()
            engine = body.get("engine", "fw")
            if engine == "adk" and not adk_available():
                raise RuntimeError("Google ADK isn't installed. Stop the studio, run `uv sync --extra adk`, restart.")
            if st["mode"] == "record":
                notes_path = CALLS / Path(body["call"]).name
                notes = notes_path.read_text(encoding="utf-8")
                call_id, call_date = call_meta(notes_path)
                gate = body.get("gate", "ask")
                confirmer = always_yes if gate == "yes" else always_no if gate == "no" else web_confirmer
                tb = Toolbox(s, notes_text=notes, call_id=call_id, call_date=call_date, confirmer=confirmer,
                             applied_by=body.get("who") or "Sam (dev)")
                tracer = Tracer("record")
                st["trace"] = str(tracer.path)
                st["output"] = run_engine(engine, RECORD_SYSTEM, record_user(notes, call_id), tb, tracer, s)
            else:
                tb = Toolbox(s, read_only=True)
                tracer = Tracer("ask")
                st["trace"] = str(tracer.path)
                st["output"] = run_engine(engine, ASK_SYSTEM, body["question"], tb, tracer, s)
            st["status"] = "done"
        except Exception as e:  # show it on the page instead of a silent failure
            st["status"], st["error"] = "error", f"{type(e).__name__}: {e}"
        finally:
            st["finished"] = time.time()
            RUN_LOCK.release()

    threading.Thread(target=work, daemon=True).start()
    return {"id": rid}


def run_view(rid: str) -> dict:
    st = RUNS_STATE.get(rid)
    if not st:
        return {"error": "unknown run"}
    view = {k: v for k, v in st.items() if not k.startswith("_")}
    view["steps"] = read_trace(st["trace"])
    view["elapsed"] = round((st.get("finished") or time.time()) - st["started"], 1)
    return view


def decide(rid: str, approve: bool) -> dict:
    st = RUNS_STATE.get(rid)
    if not st or st["status"] != "waiting":
        return {"error": "nothing is waiting for a decision"}
    st["_decision"] = approve
    st["_event"].set()
    return {"ok": True}


# ---------- Flutter app ------------------------------------------------------------------------

class FlutterApp:
    def __init__(self):
        self.proc: subprocess.Popen | None = None
        self.lines: deque[str] = deque(maxlen=60)

    def running(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> dict:
        if self.running():
            return {"ok": True, "already": True}
        if not shutil.which("flutter"):
            return {"error": "flutter is not on PATH for this terminal"}
        if not app_dir().exists():
            reset_copy()
        self.lines.clear()
        self.proc = subprocess.Popen(
            ["flutter", "run", "-d", "web-server", "--web-port", str(FLUTTER_PORT), "--web-hostname", "127.0.0.1"],
            cwd=app_dir(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
        threading.Thread(target=self._pump, daemon=True).start()
        return {"ok": True}

    def _pump(self):
        for line in self.proc.stdout:  # type: ignore[union-attr]
            self.lines.append(line.rstrip())

    def send(self, key: str) -> dict:
        if not self.running():
            return {"error": "app is not running"}
        self.proc.stdin.write(key + "\n")  # type: ignore[union-attr]
        self.proc.stdin.flush()  # type: ignore[union-attr]
        return {"ok": True}

    def stop(self) -> dict:
        if self.running():
            self.send("q")
            try:
                self.proc.wait(timeout=8)  # type: ignore[union-attr]
            except subprocess.TimeoutExpired:
                self.proc.kill()  # type: ignore[union-attr]
        return {"ok": True}

    def view(self) -> dict:
        joined = "\n".join(self.lines)
        ready = self.running() and ("is being served at" in joined or "lib/main.dart is being served" in joined
                                    or "Flutter run key commands" in joined)
        return {"running": self.running(), "ready": ready, "port": FLUTTER_PORT, "log": list(self.lines)[-12:]}


FLUTTER = FlutterApp()


# ---------- other data ---------------------------------------------------------------------------

def gateway() -> dict:
    s = load_settings()
    url = s.base_url.rstrip("/").removesuffix("/v1") + "/health"
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return {"up": r.status == 200, "model": s.model, "url": s.base_url}
    except Exception:
        return {"up": False, "model": s.model, "url": s.base_url}


def adk_available() -> bool:
    import importlib.util
    try:
        return importlib.util.find_spec("google.adk") is not None
    except ModuleNotFoundError:
        return False


def calls() -> list[dict]:
    return [{"name": p.name, "text": p.read_text(encoding="utf-8")} for p in sorted(CALLS.glob("*.md"))]


def evals() -> dict:
    out = {}
    for engine in ("fw", "raw", "adk"):
        files = sorted(RESULTS.glob(f"*-{engine}-*.json"))
        if not files:
            continue
        d = json.loads(files[-1].read_text(encoding="utf-8"))
        res = d.get("results", [])
        n = max(len(res), 1)
        out[engine] = {"file": files[-1].name, "passed": d.get("passed"), "total": d.get("total"),
                       "model": d.get("model"),
                       "avg_s": round(sum(r.get("seconds", 0) for r in res) / n, 1),
                       "avg_tokens": round(sum(r.get("tokens", 0) for r in res) / n),
                       "cases": [{"id": r["id"], "pass": r["pass"], "fails": r.get("fails", []),
                                  "seconds": r.get("seconds"), "tokens": r.get("tokens"),
                                  "model_calls": r.get("model_calls"), "output": r.get("output", ""),
                                  "trace": Path(r["trace"]).name if r.get("trace") else None} for r in res]}
    return out


def traces() -> list[dict]:
    files = sorted(RUNS.glob("*.jsonl"), reverse=True)[:40]
    out = []
    for f in files:
        steps = read_trace(f)
        summ = next((s for s in reversed(steps) if s.get("type") == "summary"), {})
        out.append({"name": f.name, "outcome": summ.get("outcome"), "latency": summ.get("total_latency_s"),
                    "model_calls": summ.get("model_calls"), "tool_calls": summ.get("tool_calls")})
    return out


def run_tests() -> dict:
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "tests/test_tools.py", "-k", "parallel", "-p",
                        "no:cacheprovider"], cwd=ROOT, capture_output=True, text=True, timeout=120)
    return {"ok": p.returncode == 0, "output": (p.stdout + p.stderr).strip()[-3000:],
            "seconds": round(time.monotonic() - t0, 1)}


# ---------- HTTP ---------------------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # keep the terminal quiet
        pass

    def _send(self, code: int, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}") if n else {}

    def do_GET(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        p = u.path
        if p in ("/", "/index.html"):
            return self._send(200, (Path(__file__).parent / "index.html").read_bytes(), "text/html; charset=utf-8")
        routes = {
            "/api/status": lambda: {**gateway(), "app_dir": str(app_dir()), "copy_exists": app_dir().exists(),
                                    "flutter": FLUTTER.view(), "adk": adk_available()},
            "/api/calls": calls,
            "/api/log": lambda: {"entries": read_log(), "arb_changes": arb_changes()},
            "/api/evals": evals,
            "/api/traces": traces,
            "/api/app": FLUTTER.view,
        }
        if p in routes:
            return self._send(200, routes[p]())
        if p == "/api/trace":
            name = Path(q.get("name", [""])[0]).name
            return self._send(200, {"name": name, "steps": read_trace(RUNS / name)})
        if p.startswith("/api/run/"):
            return self._send(200, run_view(p.split("/")[3]))
        self._send(404, {"error": "not found"})

    def do_POST(self):
        p = urlparse(self.path).path
        body = self._body()
        if p == "/api/reset":
            return self._send(200, reset_copy())
        if p == "/api/run":
            return self._send(200, start_run(body))
        if p.startswith("/api/run/") and p.endswith("/decide"):
            return self._send(200, decide(p.split("/")[3], bool(body.get("approve"))))
        if p == "/api/test":
            return self._send(200, run_tests())
        if p == "/api/app/start":
            return self._send(200, FLUTTER.start())
        if p == "/api/app/restart":
            return self._send(200, FLUTTER.send("R"))
        if p == "/api/app/stop":
            return self._send(200, FLUTTER.stop())
        self._send(404, {"error": "not found"})


def main():
    ap = argparse.ArgumentParser(description="Change Request Agent demo studio")
    ap.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()
    if not app_dir().exists():
        reset_copy()
    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"Demo studio: http://127.0.0.1:{a.port}   (app copy: {app_dir()})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        FLUTTER.stop()


if __name__ == "__main__":
    main()
