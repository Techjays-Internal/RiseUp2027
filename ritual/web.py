"""Local tester for the PM ritual. Standard library only, bound to 127.0.0.1.

  cd pm-ritual
  python3 -m ritual.web                 # then open http://127.0.0.1:8765
  python3 -m ritual.web --port 9000     # if 8765 is taken

Edit a day in the page, run it with rules or with the LLM, compare the two,
run the eval suite, and give feedback on each loop. Every run is logged to
telemetry/runs.jsonl exactly as the CLI logs it.
"""
import argparse
import json
import os
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import cli, llm, telemetry
from evals import run_evals

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "evals" / "fixtures"
PAGE = Path(__file__).resolve().parent / "static" / "index.html"
NAME_RE = re.compile(r"^[a-z0-9_-]{1,60}$")


class Handler(BaseHTTPRequestHandler):
    server_version = "PMRitual/0.1"

    # ---- helpers -------------------------------------------------------
    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b"{}"
        return json.loads(raw.decode("utf-8") or "{}")

    def _fixture_path(self, name):
        if not NAME_RE.match(name or ""):
            return None
        return FIXTURES / f"{name}.json"

    def log_message(self, fmt, *args):  # keep the terminal quiet; errors still show
        pass

    # ---- routes --------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path in ("/", "/index.html"):
            return self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if path == "/favicon.ico":
            return self._send(204, b"", "image/x-icon")
        if path == "/api/status":
            return self._send(200, {
                "llm_key_set": bool(os.environ.get("ANTHROPIC_API_KEY")),
                "model": os.environ.get("RITUAL_MODEL", llm.DEFAULT_MODEL),
                "prompt_version": cli.PROMPT_VERSION,
            })
        if path == "/api/fixtures":
            names = sorted(p.stem for p in FIXTURES.glob("*.json"))
            return self._send(200, {"fixtures": names})
        if path.startswith("/api/fixture/"):
            p = self._fixture_path(path.rsplit("/", 1)[1])
            if p is None or not p.exists():
                return self._send(404, {"error": "no such fixture"})
            return self._send(200, p.read_bytes())
        if path == "/api/stats":
            return self._send(200, telemetry.summarize())
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            body = self._body()
        except (ValueError, UnicodeDecodeError) as exc:
            return self._send(400, {"error": f"request body is not valid JSON: {exc}"})

        if path == "/api/run":
            ritual, data = body.get("ritual"), body.get("input")
            if ritual not in ("morning", "friday") or not isinstance(data, dict):
                return self._send(400, {"error": "need ritual (morning|friday) and an input object"})
            if not isinstance(data.get("today"), str) or not isinstance(data.get("meetings"), list) \
                    or not isinstance(data.get("initiatives"), list):
                return self._send(200, {"error": "input needs today (YYYY-MM-DD), meetings (list) and initiatives (list)"})
            try:
                out, meta, run_id = cli.execute(ritual, data, use_llm=bool(body.get("llm")),
                                                log=bool(body.get("log", True)))
            except Exception as exc:  # shown in the page; the server keeps running
                return self._send(200, {"error": f"{type(exc).__name__}: {exc}"})
            return self._send(200, {"run_id": run_id, "output": out, "meta": meta})

        if path == "/api/evals":
            return self._send(200, run_evals.evaluate(llm=bool(body.get("llm"))))

        if path == "/api/feedback":
            verdict = body.get("verdict")
            if verdict not in ("accepted", "edited", "dismissed") or not body.get("run_id") or not body.get("item"):
                return self._send(400, {"error": "need run_id, item and verdict"})
            telemetry.log_feedback(str(body["run_id"]), str(body["item"]), verdict, str(body.get("reason", "")))
            return self._send(200, {"logged": True})

        if path == "/api/fixture":
            name = body.get("name", "")
            p = self._fixture_path(name)
            fixture = body.get("fixture")
            if p is None:
                return self._send(400, {"error": "name must be 1-60 characters: a-z, 0-9, - or _"})
            if not isinstance(fixture, dict) or fixture.get("ritual") not in ("morning", "friday") \
                    or not isinstance(fixture.get("input"), dict) or "expected" not in fixture:
                return self._send(400, {"error": "fixture needs ritual, input and expected"})
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps(fixture, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            return self._send(200, {"saved": p.stem})

        return self._send(404, {"error": "not found"})


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ritual.web")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args(argv)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    print(f"PM Ritual tester: http://127.0.0.1:{a.port}   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
