"""A small, offline mock model server: OpenAI and Anthropic wire formats, incl. streaming.

Shared test fixture for M01, M02, M08 and M12 (DECISIONS.md M01-Q3). Standard library only;
never imported by ``telltale.init()``.

Routes:
- ``POST /v1/chat/completions`` (OpenAI; ``stream`` + ``stream_options.include_usage``)
- ``POST /v1/messages`` (Anthropic; ``stream`` with message_start … message_stop events)
- ``GET /health``

Responses come from a script (``server.script(Reply(...), ...)``, answered in order) and
fall back to an echo reply. A ``Reply`` can carry text, tool calls, usage (incl. cache
read/write tokens) or an HTTP error status. Every request is recorded (path, headers, body).

Run standalone: ``python -m telltale.testing --port 8765`` (prints its URL).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    id: str | None = None


@dataclass
class Reply:
    """One scripted model turn."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int | None = None  # default: estimated from the request
    output_tokens: int | None = None  # default: estimated from the reply
    cache_read: int = 0
    cache_write: int = 0
    status: int = 200  # non-200 → provider-shaped error body
    error: str = "mock server error"
    model: str | None = None  # default: the requested model
    delay_s: float = 0.0


@dataclass
class RecordedRequest:
    method: str
    path: str
    headers: dict[str, str]
    body: dict[str, Any]


def _estimate_tokens(obj: Any) -> int:
    return max(1, len(json.dumps(obj, ensure_ascii=False)) // 4)


def _last_user_text(body: dict[str, Any]) -> str:
    for msg in reversed(body.get("messages") or []):
        if msg.get("role") == "user":
            content = msg.get("content")
            if isinstance(content, str):
                return content
            if isinstance(content, list):
                return " ".join(
                    str(p.get("text", "")) for p in content if isinstance(p, dict)
                ).strip()
    return ""


class MockModelServer:
    """Threaded HTTP server on 127.0.0.1. Use as a context manager or start()/stop()."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self._replies: deque[Reply] = deque()
        self._lock = threading.Lock()
        self.requests: list[RecordedRequest] = []
        self._counter = 0
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args: Any) -> None:  # quiet
                return None

            def do_GET(self) -> None:  # noqa: N802
                if self.path.rstrip("/") == "/health":
                    self._json(200, {"ok": True})
                else:
                    self._json(404, {"error": "not found"})

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b""
                try:
                    body = json.loads(raw or b"{}")
                except ValueError:
                    body = {}
                path = self.path.split("?")[0].rstrip("/")
                server._record(self.command, path, dict(self.headers.items()), body)
                if path.endswith("/chat/completions"):
                    server._openai(self, body)
                elif path.endswith("/messages"):
                    server._anthropic(self, body)
                else:
                    self._json(404, {"error": {"message": f"unknown route {path}"}})

            def _json(self, status: int, payload: dict[str, Any]) -> None:
                data = json.dumps(payload).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _sse_start(self) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True

            def _sse(self, data: str, event: str | None = None) -> None:
                chunk = (f"event: {event}\n" if event else "") + f"data: {data}\n\n"
                self.wfile.write(chunk.encode())
                self.wfile.flush()

        self._httpd = ThreadingHTTPServer((host, port), Handler)
        self._httpd.daemon_threads = True
        self._thread: threading.Thread | None = None

    # --- lifecycle --------------------------------------------------------------------
    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def openai_base_url(self) -> str:
        return self.url + "/v1"

    @property
    def anthropic_base_url(self) -> str:
        return self.url

    def start(self) -> MockModelServer:
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._httpd.serve_forever, name="mock-model-server", daemon=True
            )
            self._thread.start()
        return self

    def stop(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()
        self._thread = None

    def __enter__(self) -> MockModelServer:
        return self.start()

    def __exit__(self, *exc: Any) -> None:
        self.stop()

    # --- scripting --------------------------------------------------------------------
    def script(self, *replies: Reply) -> MockModelServer:
        with self._lock:
            self._replies.extend(replies)
        return self

    def reset(self) -> None:
        with self._lock:
            self._replies.clear()
            self.requests.clear()

    def _record(self, method: str, path: str, headers: dict[str, str], body: dict) -> None:
        with self._lock:
            self.requests.append(RecordedRequest(method, path, headers, body))

    def _next(self, body: dict[str, Any]) -> Reply:
        with self._lock:
            self._counter += 1
            if self._replies:
                return self._replies.popleft()
        return Reply(text=f"ok: {_last_user_text(body)[:200]}")

    def _id(self, prefix: str) -> str:
        return f"{prefix}{self._counter:06d}"

    # --- OpenAI -----------------------------------------------------------------------
    def _openai(self, h: Any, body: dict[str, Any]) -> None:
        reply = self._next(body)
        if reply.delay_s:
            time.sleep(reply.delay_s)
        if reply.status != 200:
            h._json(reply.status, {"error": {"message": reply.error, "type": "server_error"}})
            return
        model = reply.model or body.get("model") or "mock-model"
        in_tok = (
            reply.input_tokens
            if reply.input_tokens is not None
            else _estimate_tokens(body.get("messages"))
        )
        out_tok = (
            reply.output_tokens if reply.output_tokens is not None else max(1, len(reply.text) // 4)
        )
        usage = {
            "prompt_tokens": in_tok,
            "completion_tokens": out_tok,
            "total_tokens": in_tok + out_tok,
            "prompt_tokens_details": {"cached_tokens": reply.cache_read},
        }
        tool_calls = [
            {
                "id": tc.id or f"call_{i}_{self._counter}",
                "type": "function",
                "function": {"name": tc.name, "arguments": json.dumps(tc.arguments)},
            }
            for i, tc in enumerate(reply.tool_calls)
        ]
        finish = "tool_calls" if tool_calls else "stop"
        cid, created = self._id("chatcmpl-mock"), int(time.time())
        if not body.get("stream"):
            message: dict[str, Any] = {"role": "assistant", "content": reply.text or None}
            if tool_calls:
                message["tool_calls"] = tool_calls
            h._json(
                200,
                {
                    "id": cid,
                    "object": "chat.completion",
                    "created": created,
                    "model": model,
                    "choices": [{"index": 0, "message": message, "finish_reason": finish}],
                    "usage": usage,
                },
            )
            return
        h._sse_start()

        def chunk(delta: dict[str, Any], finish_reason: str | None = None) -> str:
            return json.dumps(
                {
                    "id": cid,
                    "object": "chat.completion.chunk",
                    "created": created,
                    "model": model,
                    "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
                }
            )

        h._sse(chunk({"role": "assistant", "content": ""}))
        for piece in _pieces(reply.text):
            h._sse(chunk({"content": piece}))
        for i, tc in enumerate(tool_calls):
            h._sse(chunk({"tool_calls": [{"index": i, **tc}]}))
        h._sse(chunk({}, finish))
        if (body.get("stream_options") or {}).get("include_usage"):
            h._sse(
                json.dumps(
                    {
                        "id": cid,
                        "object": "chat.completion.chunk",
                        "created": created,
                        "model": model,
                        "choices": [],
                        "usage": usage,
                    }
                )
            )
        h._sse("[DONE]")

    # --- Anthropic --------------------------------------------------------------------
    def _anthropic(self, h: Any, body: dict[str, Any]) -> None:
        reply = self._next(body)
        if reply.delay_s:
            time.sleep(reply.delay_s)
        if reply.status != 200:
            h._json(
                reply.status,
                {"type": "error", "error": {"type": "api_error", "message": reply.error}},
            )
            return
        model = reply.model or body.get("model") or "mock-claude"
        in_tok = (
            reply.input_tokens
            if reply.input_tokens is not None
            else _estimate_tokens(body.get("messages"))
        )
        out_tok = (
            reply.output_tokens if reply.output_tokens is not None else max(1, len(reply.text) // 4)
        )
        usage = {
            "input_tokens": in_tok,
            "output_tokens": out_tok,
            "cache_read_input_tokens": reply.cache_read,
            "cache_creation_input_tokens": reply.cache_write,
        }
        content: list[dict[str, Any]] = []
        if reply.text:
            content.append({"type": "text", "text": reply.text})
        for i, tc in enumerate(reply.tool_calls):
            content.append(
                {
                    "type": "tool_use",
                    "id": tc.id or f"toolu_{i}_{self._counter}",
                    "name": tc.name,
                    "input": tc.arguments,
                }
            )
        stop = "tool_use" if reply.tool_calls else "end_turn"
        mid = self._id("msg_mock")
        if not body.get("stream"):
            h._json(
                200,
                {
                    "id": mid,
                    "type": "message",
                    "role": "assistant",
                    "model": model,
                    "content": content,
                    "stop_reason": stop,
                    "stop_sequence": None,
                    "usage": usage,
                },
            )
            return
        h._sse_start()
        start_usage = {**usage, "output_tokens": 1}
        h._sse(
            json.dumps(
                {
                    "type": "message_start",
                    "message": {
                        "id": mid,
                        "type": "message",
                        "role": "assistant",
                        "model": model,
                        "content": [],
                        "stop_reason": None,
                        "stop_sequence": None,
                        "usage": start_usage,
                    },
                }
            ),
            "message_start",
        )
        for idx, block in enumerate(content):
            if block["type"] == "text":
                start = {"type": "text", "text": ""}
                deltas = [{"type": "text_delta", "text": p} for p in _pieces(block["text"])]
            else:
                start = {**block, "input": {}}
                deltas = [{"type": "input_json_delta", "partial_json": json.dumps(block["input"])}]
            h._sse(
                json.dumps({"type": "content_block_start", "index": idx, "content_block": start}),
                "content_block_start",
            )
            for d in deltas:
                h._sse(
                    json.dumps({"type": "content_block_delta", "index": idx, "delta": d}),
                    "content_block_delta",
                )
            h._sse(json.dumps({"type": "content_block_stop", "index": idx}), "content_block_stop")
        h._sse(
            json.dumps(
                {
                    "type": "message_delta",
                    "delta": {"stop_reason": stop, "stop_sequence": None},
                    "usage": {"output_tokens": out_tok},
                }
            ),
            "message_delta",
        )
        h._sse(json.dumps({"type": "message_stop"}), "message_stop")


def _pieces(text: str, size: int = 8) -> list[str]:
    return [text[i : i + size] for i in range(0, len(text), size)] if text else []


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Telltale mock model server (offline)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)
    server = MockModelServer(args.host, args.port)
    print(server.url, flush=True)
    with contextlib.suppress(KeyboardInterrupt):
        server._httpd.serve_forever()


if __name__ == "__main__":
    main()
