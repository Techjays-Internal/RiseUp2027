"""Test helpers shared by Telltale modules. Never imported by ``telltale.init()``.

- ``MockModelServer`` / ``Reply`` / ``ToolCall``: offline OpenAI + Anthropic mock (streaming,
  usage and cache tokens, scripted tool calls and errors).
- ``CollectorStub``: an OTLP/HTTP endpoint that keeps the raw request bytes.
- ``reset()``: tear down the SDK and OpenTelemetry globals between tests.
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from telltale.testing.mock_server import MockModelServer, RecordedRequest, Reply, ToolCall

__all__ = [
    "CollectorStub",
    "GcPauses",
    "MockModelServer",
    "RecordedRequest",
    "Reply",
    "ToolCall",
    "finished_spans",
    "percentile",
    "reset",
    "span_attrs",
    "span_named",
    "span_redactions",
]


def reset() -> None:
    """Shut Telltale down and clear OpenTelemetry's set-once globals (tests only)."""
    import telltale
    from telltale import _log

    telltale.shutdown()
    _log.reset_once()
    try:
        from opentelemetry import trace
        from opentelemetry.util._once import Once

        trace._TRACER_PROVIDER_SET_ONCE = Once()  # type: ignore[attr-defined]
        trace._TRACER_PROVIDER = None  # type: ignore[attr-defined]
    except Exception:
        pass


class CollectorStub:
    """Minimal OTLP/HTTP receiver: records ``(path, headers, raw body bytes)`` per POST."""

    def __init__(self, status: int = 200) -> None:
        self.requests: list[tuple[str, dict[str, str], bytes]] = []
        self.status = status
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return None

            def do_POST(self) -> None:  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else b""
                stub.requests.append((self.path, dict(self.headers.items()), body))
                self.send_response(stub.status)
                self.send_header("Content-Type", "application/x-protobuf")
                self.send_header("Content-Length", "0")
                self.end_headers()

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._httpd.daemon_threads = True
        self._thread = threading.Thread(target=self._httpd.serve_forever, daemon=True)

    @property
    def url(self) -> str:
        host, port = self._httpd.server_address[:2]
        return f"http://{host}:{port}"

    @property
    def raw(self) -> bytes:
        return b"".join(body for _, _, body in self.requests)

    def __enter__(self) -> CollectorStub:
        self._thread.start()
        return self

    def __exit__(self, *exc: Any) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


# --- span helpers -------------------------------------------------------------------------


def finished_spans(exporter: Any, timeout_s: float = 5.0) -> list[Any]:
    """Flush Telltale and return an in-memory exporter's spans."""
    import telltale

    telltale.flush(timeout_s)
    return list(exporter.get_finished_spans())


def span_attrs(span: Any) -> dict[str, Any]:
    return dict(span.attributes or {})


def span_named(spans: list[Any], name: str) -> Any:
    matches = [s for s in spans if s.name == name]
    assert matches, f"no span named {name!r} in {[s.name for s in spans]}"
    return matches[0]


def span_redactions(span: Any) -> list[dict[str, str]]:
    raw = span_attrs(span).get("telltale.redactions")
    return json.loads(raw) if raw else []


# --- timing helpers (DECISIONS.md D-09) ---------------------------------------------------


class GcPauses:
    """Record CPython GC pauses (``gc.callbacks``) so timing tests can exclude them (D-09).

    with GcPauses() as gcp:
        ...time samples (t0, t1)...
    clean = [d for d, t0, t1 in samples if not gcp.overlaps(t0, t1)]
    """

    def __init__(self) -> None:
        self.pauses: list[tuple[float, float]] = []
        self._start: float | None = None

    def _cb(self, phase: str, info: dict) -> None:
        import time

        now = time.perf_counter()
        if phase == "start":
            self._start = now
        elif self._start is not None:
            self.pauses.append((self._start, now))
            self._start = None

    def __enter__(self) -> GcPauses:
        import gc

        gc.callbacks.append(self._cb)
        return self

    def __exit__(self, *exc: Any) -> None:
        import gc

        gc.callbacks.remove(self._cb)

    def overlaps(self, t0: float, t1: float) -> bool:
        return any(a <= t1 and b >= t0 for a, b in self.pauses)

    @property
    def max_pause(self) -> float:
        return max((b - a for a, b in self.pauses), default=0.0)


def percentile(values: list[float], q: float) -> float:
    """Nearest-rank percentile, ``q`` in [0, 1]."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]
