"""The mock store websites, served over local HTTP so the page tool makes real network calls.

Week 2: the harness needs something that can time out, fail and recover. Each store in
mock_data/stores.json can carry a "fault" that this server acts out:
  {"type": "down"}                   every request returns 503
  {"type": "flaky", "fail_first": N} the first N requests for a page in a run return 503, then it works
  {"type": "slow", "delay_s": S}     every response waits S seconds (longer than the client timeout)

Flaky counters are kept per run (X-Run-Id header) so runs in parallel don't share them.
"""

import json
import threading
import time
from collections import defaultdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import MOCK_DATA

_server: ThreadingHTTPServer | None = None
_lock = threading.Lock()


def _faults() -> dict[str, dict]:
    """site folder (e.g. 'sites/stylehub-edappally') -> fault"""
    stores = json.loads((MOCK_DATA / "stores.json").read_text())["stores"]
    return {s["offers_url"].rsplit("/", 1)[0]: s["fault"] for s in stores if s.get("offers_url") and s.get("fault")}


class _Handler(BaseHTTPRequestHandler):
    faults: dict[str, dict] = {}
    hits: dict[tuple[str, str], int] = defaultdict(int)

    def do_GET(self):
        path = self.path.split("?", 1)[0].lstrip("/")
        fault = self.faults.get(path.rsplit("/", 1)[0], {})
        with _lock:
            self.hits[(self.headers.get("X-Run-Id", ""), path)] += 1
            hit = self.hits[(self.headers.get("X-Run-Id", ""), path)]
        if fault.get("type") == "slow":
            time.sleep(fault.get("delay_s", 30))
        if fault.get("type") == "down" or (fault.get("type") == "flaky" and hit <= fault.get("fail_first", 1)):
            return self._send(503, b"Service Unavailable")
        file = (MOCK_DATA / path).resolve()
        if not file.is_relative_to(MOCK_DATA.resolve()) or not file.is_file():
            return self._send(404, b"Not Found")
        self._send(200, file.read_bytes(), "text/html; charset=utf-8")

    def _send(self, status: int, body: bytes, content_type: str = "text/plain"):
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):  # the client gave up (timeout): nothing to do
            pass

    def log_message(self, *args):  # keep the CLI output clean
        pass


def base_url() -> str:
    """Start the server once per process (background thread, random free port) and return its URL."""
    global _server
    with _lock:
        if _server is None:
            _Handler.faults = _faults()
            _server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            _server.daemon_threads = True
            threading.Thread(target=_server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{_server.server_address[1]}"
