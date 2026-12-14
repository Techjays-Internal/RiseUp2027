"""A scripted OpenAI-compatible gateway on loopback, for offline tests."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


def reply(text: str = "", calls: list[tuple[str, dict]] | None = None, tokens=(10, 5)) -> dict:
    msg: dict[str, Any] = {"role": "assistant", "content": text}
    if calls:
        msg["tool_calls"] = [
            {"id": f"call_{i}", "type": "function",
             "function": {"name": n, "arguments": json.dumps(a)}}
            for i, (n, a) in enumerate(calls)
        ]
    return {
        "model": "gpt-test",
        "choices": [{"index": 0, "message": msg,
                     "finish_reason": "tool_calls" if calls else "stop"}],
        "usage": {"prompt_tokens": tokens[0], "completion_tokens": tokens[1]},
    }


class FakeGateway:
    def __init__(self, replies: list[dict], status: int = 200) -> None:
        self.replies = list(replies)
        self.requests: list[dict] = []
        self.status = status
        gw = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # noqa: ANN002
                return

            def do_POST(self):  # noqa: N802
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                gw.requests.append({"path": self.path, "body": body,
                                    "auth": self.headers.get("Authorization")})
                if gw.status != 200:
                    out, code = b'{"error": "nope"}', gw.status
                elif gw.replies:
                    out, code = json.dumps(gw.replies.pop(0)).encode(), 200
                else:
                    out, code = b'{"error": "script exhausted"}', 400
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_port}/v1"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
