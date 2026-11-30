"""Local demo UI: pick a complexity level, pick a lead, run it through any build, compare the results.

  uv run python -m ui.server            # then open http://127.0.0.1:8000
  uv run python -m ui.server --port 8001

Needs the subAPI gateway running for real runs (README §2). Standard library only: no extra dependencies.
Every run is a normal run: it writes the usual JSONL trace in traces/ and is graded with the same checks
as the eval runner (evals/checks.py).
"""

from __future__ import annotations

import argparse
import json
import traceback
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from evals.checks import check_case, passed, signal_diff
from qualifier import config
from qualifier.cli import AGENTS, SETS, run_agent

HERE = Path(__file__).resolve().parent

# Complexity levels the page offers. Each is a dataset plus a filter on the `hard` flag.
LEVELS = {
    "basic": {"label": "Basic", "set": "v1", "hard": None,
              "note": "The 19-case Week 1 gate: hot, warm, cold, opt-out, injection, missing CRM record"},
    "routine": {"label": "Routine", "set": "v2", "hard": False,
                "note": "Larger-set leads a fixed pipeline should handle: one clear contact, one clear company"},
    "hard": {"label": "Hard", "set": "v2", "hard": True,
             "note": "Forwarded emails, look-alike company names, merged or moved records: the next lookup depends on the last result"},
}


def load_level(level: str) -> list[dict]:
    spec = LEVELS[level]
    cases = [json.loads(l) for l in SETS[spec["set"]].read_text().splitlines() if l.strip()]
    if spec["hard"] is not None:
        cases = [c for c in cases if bool(c.get("hard")) == spec["hard"]]
    return cases


def case_summary(c: dict) -> dict:
    e = c["expected"]
    return {"id": c["id"], "type": c.get("type") or c["category"], "hard": c.get("hard", False),
            "email": c["input"]["email"], "message": c["input"]["message"],
            "expected": {"tiers": e.get("tiers"), "score": e.get("score"), "owner_id": e.get("owner_id"),
                         "email_types": e.get("email_types"), "lead_id": e.get("lead_id"),
                         "company_name": e.get("company_name"), "breakdown": e.get("breakdown")}}


def read_trace(path: str | None) -> list[dict]:
    if not path or not Path(path).exists():
        return []
    events = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        e.pop("output", None)  # the result is returned separately
        for k in ("args", "result"):
            if k in e and not isinstance(e[k], str):  # ADK traces keep args as a dict
                e[k] = json.dumps(e[k], default=str)
            if isinstance(e.get(k), str) and len(e[k]) > 1200:
                e[k] = e[k][:1200] + " …"
        events.append(e)
    return events


def run_case(level: str, case_id: str, agent: str) -> dict:
    case = next(c for c in load_level(level) if c["id"] == case_id)
    out = run_agent(agent, case["input"]["email"], case["input"]["message"])
    checks = check_case(case, out)
    t = out["trace"]
    return {"agent": agent, "case_id": case_id, "status": out["status"], "result": out["result"],
            "checks": checks, "passed": passed(checks), "signal_diff": signal_diff(case, out),
            "trace": {k: t.get(k) for k in ("steps", "model_calls", "tool_calls", "input_tokens", "output_tokens",
                                            "cost_usd", "latency_ms", "trace_file")},
            "events": read_trace(t.get("trace_file"))}


def gateway_up() -> bool:
    if config.LLM_BACKEND != "subapi":
        return True
    try:
        with urllib.request.urlopen(config.SUBAPI_BASE_URL.rstrip("/") + "/models", timeout=2):
            return True
    except Exception:
        return False


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, default=str).encode())

    def log_message(self, fmt, *args):  # quieter console: one line per API call
        if "/api/" in str(args[0] if args else ""):
            super().log_message(fmt, *args)

    def do_GET(self):
        path, _, query = self.path.partition("?")
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if path in ("/", "/index.html"):
            return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/meta":
            return self._json({"agents": AGENTS, "default_agent": "openai", "model": config.MODEL,
                               "backend": config.LLM_BACKEND, "gateway_up": gateway_up(),
                               "levels": {k: {"label": v["label"], "note": v["note"]} for k, v in LEVELS.items()}})
        if path == "/api/cases":
            level = params.get("level", "basic")
            if level not in LEVELS:
                return self._json({"error": f"unknown level {level!r}"}, 400)
            return self._json({"level": level, "cases": [case_summary(c) for c in load_level(level)]})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        if self.path != "/api/run":
            return self._json({"error": "not found"}, 404)
        body: dict = {}
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            level, case_id, agent = body.get("level"), body.get("case_id"), body.get("agent")
            if level not in LEVELS or agent not in AGENTS:
                return self._json({"error": "level or agent missing or unknown"}, 400)
            self._json(run_case(level, case_id, agent))
        except StopIteration:
            self._json({"error": f"case {body.get('case_id')!r} not in level {body.get('level')!r}"}, 404)
        except Exception as e:  # show the failure in the page instead of a dropped connection
            traceback.print_exc()
            self._json({"error": f"{type(e).__name__}: {e}"}, 500)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=8000)
    p.add_argument("--host", default="127.0.0.1")
    a = p.parse_args(argv)
    srv = ThreadingHTTPServer((a.host, a.port), Handler)
    print(f"Lead Qualifier demo UI on http://{a.host}:{a.port}  (gateway {'up' if gateway_up() else 'DOWN'})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
