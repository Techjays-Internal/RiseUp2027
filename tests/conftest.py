"""Shared fixtures: a fake OpenAI-compatible HTTP server, and the mock-mode expected-verdict check.

Test files never import each other (`from tests.x import ...` fails without tests/__init__.py): anything shared
lives here as a fixture.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

_GOOD = {"id": "x", "object": "chat.completion", "created": 0, "model": "fake",
         "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps({"explanation": "ok"})},
                      "finish_reason": "stop"}],
         "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}


@pytest.fixture
def fake_server():
    """Start a fake OpenAI-compatible server; `script` is a list of (status, body_bytes|dict, headers, delay)."""
    state: dict = {"script": [], "bodies": []}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            state["bodies"].append(json.loads(self.rfile.read(n) or b"{}"))
            status, body, headers, delay = state["script"].pop(0) if state["script"] else (200, _GOOD, {}, 0)
            if delay:
                threading.Event().wait(delay)  # not time.sleep: tests patch it globally
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            try:
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                for k, v in headers.items():
                    self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            except OSError:
                pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    state["url"] = f"http://127.0.0.1:{srv.server_address[1]}/v1"
    yield state
    srv.shutdown()
    srv.server_close()


@pytest.fixture
def check_case_matches_expected():
    """Run one case in mock mode and assert verdict, failed rules, overcharge and explanation match expected.json."""
    from verdictiq.adapters.facts_json import load_expected
    from verdictiq.config import get_settings
    from verdictiq.graph import run_case
    from verdictiq.llm import MockLLM
    from verdictiq.rules.engine import load_pack_by_id
    from verdictiq.trace import Tracer

    pack = load_pack_by_id("freight_ratecard")

    def check(case_dir, **run_kw):
        state = run_case(case_dir, pack, MockLLM(get_settings("mock")), Tracer(write=False), **run_kw)
        exp = load_expected(case_dir)
        assert state["verdict"] == exp.verdict
        assert sorted(state["failed_rules"]) == sorted(exp.failed_rules)
        assert state["overcharge"] == pytest.approx(exp.expected_overcharge, abs=1.0)
        assert state["explanation"]
        return state
    return check
