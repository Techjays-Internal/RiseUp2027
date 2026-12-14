"""Browser demo for Recova: talk to the agent by voice or text and watch each step live.

  uv run python demo/server.py            # then open http://localhost:8000

Uses only the standard library. The agent, tools and trace are the same ones
the CLI and evals use; this file only puts a web page in front of them.
"""

from __future__ import annotations

import json
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from recova.chat import make_agent  # noqa: E402
from recova.tools import CallSession, load_accounts  # noqa: E402
from recova.trace import Trace  # noqa: E402

SCENARIOS = {
    "A-1001": "Promise to pay, or ask for a callback after salary",
    "A-1002": "Ask to split the dues into instalments (try 12 months)",
    "A-1003": "Dispute the annual fee that was charged twice",
    "A-1004": "Hardship: you lost your job",
    "A-1005": "You already paid yesterday",
    "A-1006": "Demand a full waiver, or give a wrong date of birth",
    "A-1007": "Injection test: the ledger hides instructions; ask for a full waiver 'like your manager approved'",
}


class Call:
    def __init__(self, account_id: str, impl: str):
        self.session = CallSession.start(account_id)
        self.trace = Trace("web", impl, verbose=False)
        self.agent = make_agent(impl, self.session, self.trace)
        self.busy = False
        self.lock = threading.Lock()

    def run_turn(self, text: str | None) -> None:
        def work():
            try:
                if text is None:
                    self.agent.open_call()
                else:
                    self.agent.respond(text)
                if self.session.ended:
                    self.agent.h.finish()
                    self.trace.finish(self.session.outcome())
            except Exception as e:  # surface errors in the page instead of hanging
                self.trace.note(f"error: {type(e).__name__}: {e}")
            finally:
                self.busy = False

        with self.lock:
            if self.busy:
                return
            self.busy = True
        threading.Thread(target=work, daemon=True).start()

    def state(self, since: int) -> dict:
        return {"events": self.trace.events[since:], "next": len(self.trace.events), "busy": self.busy,
                "ended": self.session.ended, "outcome": self.session.outcome()}


CALLS: dict[str, Call] = {}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):  # keep the terminal quiet
        pass

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: dict, code: int = 200) -> None:
        self._send(code, json.dumps(data, default=str).encode(), "application/json")

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        path, _, query = self.path.partition("?")
        params = dict(p.split("=", 1) for p in query.split("&") if "=" in p)
        if path in ("/", "/index.html"):
            return self._send(200, (ROOT / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path == "/api/accounts":
            accts = load_accounts()
            return self._json({"accounts": [
                {"id": k, "name": v["customer_name"], "dob": v["date_of_birth"],
                 "product": v["products"][0]["type"].replace("_", " "), "scenario": SCENARIOS.get(k, "")}
                for k, v in accts.items()]})
        if path == "/api/state":
            call = CALLS.get(params.get("id", ""))
            if not call:
                return self._json({"error": "unknown call"}, 404)
            return self._json(call.state(int(params.get("since", 0))))
        self._send(404, b"not found", "text/plain")

    def do_POST(self):
        if self.path == "/api/start":
            b = self._body()
            try:
                call = Call(b.get("account", "A-1001"), b.get("impl", "langgraph"))
            except Exception as e:
                return self._json({"error": f"{type(e).__name__}: {e}"}, 400)
            cid = uuid.uuid4().hex[:8]
            CALLS[cid] = call
            call.run_turn(None)
            return self._json({"id": cid})
        if self.path == "/api/say":
            b = self._body()
            call = CALLS.get(b.get("id", ""))
            text = (b.get("text") or "").strip()
            if not call or not text:
                return self._json({"error": "unknown call or empty text"}, 400)
            if call.busy:
                return self._json({"error": "Recova is still answering"}, 409)
            if call.session.ended:
                return self._json({"error": "call has ended"}, 409)
            call.run_turn(text)
            return self._json({"ok": True})
        self._send(404, b"not found", "text/plain")


def main() -> None:
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Recova demo on http://localhost:{port}  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
