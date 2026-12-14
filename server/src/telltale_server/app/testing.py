"""Test helpers for the server (used by M09 tests and demos; never used at runtime).

* ``settings_for`` — config for a throwaway server (temp DuckDB, decision service down).
* ``down_decide_client`` — the real M05 ``DecideClient`` pointed at a closed port, so model
  sensors exercise their fallback exactly as when the service is down.
* ``LiveServer`` — run the real app under uvicorn on a free localhost port (for SSE tests).
* ``read_sse`` — parse SSE frames from a streaming httpx response.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx

from telltale_core.config import DecisionModelConfig, Settings, load_config

REPO_ROOT = Path(__file__).resolve().parents[4]
OTLP_FIXTURES = REPO_ROOT / "fixtures" / "otlp"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def closed_url() -> str:
    """A localhost URL nothing listens on (connection refused immediately)."""
    return f"http://127.0.0.1:{free_port()}"


def settings_for(db: str | Path, *, extra: dict[str, Any] | None = None, **server: Any) -> Settings:
    """Config for a throwaway server; ``server`` keys go to the ``server`` section, ``extra``
    adds other sections (e.g. ``{"scanner": {...}}``)."""
    overrides: dict[str, Any] = {
        "storage": {"url": str(db)},
        "queue": {"sweep_interval_s": 0.2, "visibility_timeout_s": 30.0},
        "models": {"decision": {"url": closed_url(), "timeout_s": 0.2}},
        "server": {"workers": 2, "static_dir": str(Path(db).parent / "no-static"), **server},
    }
    for section, values in (extra or {}).items():
        overrides[section] = {**overrides.get(section, {}), **values}
    return load_config(overrides=overrides)


def down_decide_client(settings: Settings | None = None) -> Any:
    from telltale_models.client import DecideClient

    cfg = settings.models.decision if settings else DecisionModelConfig(url=closed_url())
    return DecideClient(cfg, retries=0)


def fixture_files() -> list[Path]:
    return sorted(OTLP_FIXTURES.glob("*.json"))


def fixture_route(path: Path) -> tuple[str, Any]:
    """(route, JSON body) for a fixture: hook lists go to /ingest/hook, OTLP to /ingest/otlp."""
    data = json.loads(path.read_text(encoding="utf-8"))
    return ("/ingest/hook" if isinstance(data, list) else "/ingest/otlp"), data


def with_raw_canaries(body: Any) -> Any:
    """A fixture body with every ``[SECRET:<type>:<hash>]`` placeholder replaced by the raw
    canary value (fixtures are committed redacted; this rebuilds what an agent really sent)."""
    import re

    from telltale_core.canary import load_canaries

    canaries = load_canaries()
    pattern = re.compile(r"\[SECRET:([a-z0-9_]+):[0-9a-f]{8}\]")
    text = json.dumps(body)
    text = pattern.sub(lambda m: json.dumps(canaries.get(m.group(1), m.group(0)))[1:-1], text)
    return json.loads(text)


def drained(app: Any) -> bool:
    """True when the server has no span queued, routed to a worker or being sensed."""
    rt = app.state.rt
    return rt.queue.size() == 0 and rt.queue.in_flight() == 0 and rt.pipeline.routed() == 0


def wait_drained(client: Any, timeout: float = 5.0) -> None:
    wait_for(lambda: drained(client.app), timeout=timeout)


def wait_for(pred: Callable[[], Any], timeout: float = 5.0, interval: float = 0.02) -> Any:
    """Poll ``pred`` until it returns something truthy; raise ``TimeoutError`` otherwise."""
    deadline = time.monotonic() + timeout
    while True:
        value = pred()
        if value:
            return value
        if time.monotonic() > deadline:
            raise TimeoutError(f"condition not met within {timeout}s")
        time.sleep(interval)


class LiveServer:
    """The real app under uvicorn in a background thread on 127.0.0.1:<free port>."""

    def __init__(self, app: Any) -> None:
        import uvicorn

        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        config = uvicorn.Config(
            app,
            host="127.0.0.1",
            port=self.port,
            log_level="warning",
            lifespan="on",
            timeout_graceful_shutdown=1,
        )
        self.server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self.server.run, daemon=True)

    def __enter__(self) -> LiveServer:
        self._thread.start()
        wait_for(lambda: self.server.started, timeout=15)
        return self

    def __exit__(self, *exc: object) -> None:
        self.server.should_exit = True
        self._thread.join(timeout=15)

    @property
    def app(self) -> Any:
        return self.server.config.app


def read_sse(lines: Iterator[str]) -> Iterator[dict[str, Any]]:
    """Yield SSE frames ``{"id", "event", "data"}`` from ``response.iter_lines()``."""
    frame: dict[str, Any] = {}
    for line in lines:
        if line == "":
            if "data" in frame:
                frame["data"] = json.loads(frame["data"])
                yield frame
            frame = {}
            continue
        if line.startswith(":"):
            continue
        key, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if key == "data":
            frame["data"] = frame.get("data", "") + value
        elif key in ("id", "event"):
            frame[key] = value


def stream(
    url: str, last_event_id: int | None = None, timeout: float = 10.0, *, query: bool = False
) -> Any:
    """Open ``GET /api/stream`` (context manager yielding the httpx response); the resume ID
    goes in the ``Last-Event-ID`` header, or the ``last_event_id`` query with ``query``."""
    headers: dict[str, str] = {}
    target = url + "/api/stream"
    if last_event_id is not None:
        if query:
            target += f"?last_event_id={last_event_id}"
        else:
            headers["Last-Event-ID"] = str(last_event_id)
    client = httpx.Client(timeout=httpx.Timeout(timeout, read=timeout))
    return _StreamCtx(client, target, headers)


class _StreamCtx:
    def __init__(self, client: httpx.Client, url: str, headers: dict[str, str]) -> None:
        self.client, self.url, self.headers = client, url, headers
        self._cm: Any = None

    def __enter__(self) -> httpx.Response:
        self._cm = self.client.stream("GET", self.url, headers=self.headers)
        return self._cm.__enter__()

    def __exit__(self, *exc: object) -> None:
        try:
            self._cm.__exit__(*exc)
        finally:
            self.client.close()


# --- OTLP builders ------------------------------------------------------------------------

T0_NS = 1796115600000000000  # 2026-12-01T09:00:00Z


def attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        v: dict[str, Any] = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    elif isinstance(value, float):
        v = {"doubleValue": value}
    else:
        v = {"stringValue": str(value)}
    return {"key": key, "value": v}


def otlp_span(
    span_id: str,
    attrs: dict[str, Any],
    *,
    trace_id: str = "a" * 32,
    start_s: float = 0.0,
    dur_s: float = 0.5,
    name: str = "span",
    parent: str = "",
) -> dict[str, Any]:
    start = T0_NS + int(start_s * 1e9)
    return {
        "traceId": trace_id,
        "spanId": span_id,
        "parentSpanId": parent,
        "name": name,
        "kind": 3,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(start + int(dur_s * 1e9)),
        "attributes": [attr(k, v) for k, v in attrs.items()],
        "status": {"code": 1},
    }


def otlp_doc(spans: list[dict[str, Any]], service: str = "agent") -> dict[str, Any]:
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [attr("service.name", service)]},
                "scopeSpans": [{"scope": {"name": "test"}, "spans": spans}],
            }
        ]
    }


def llm_attrs(
    session: str,
    *,
    text: str = "hello",
    agent: str = "agent",
    step: int | None = None,
    **extra: Any,
) -> dict[str, Any]:
    base: dict[str, Any] = {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "anthropic",
        "gen_ai.request.model": "claude-sonnet",
        "gen_ai.usage.input_tokens": 100,
        "gen_ai.usage.output_tokens": 10,
        "telltale.event.type": "llm_call",
        "telltale.input": text,
        "telltale.output": "ok",
        "gen_ai.conversation.id": session,
        "telltale.session.source": "telltale.session",
        "telltale.capture.layer": "L1",
        "telltale.agent": agent,
    }
    if step is not None:
        base["telltale.loop.step"] = step
    base.update(extra)
    return base
