"""Integration fixtures: a real LiteLLM proxy process (``python -m telltale_proxy serve``),
a mock provider and a fake OTLP/HTTP collector, all on loopback free ports. No internet."""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from telltale_proxy import mock_upstream

pytestmark = pytest.mark.integration


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve_in_thread(app, port: int) -> uvicorn.Server:
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", loop="asyncio")
    )
    threading.Thread(target=server.run, daemon=True).start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    return server


@dataclass
class Collector:
    port: int
    spans: list[dict[str, Any]] = field(default_factory=list)

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def wait_for(self, n: int, timeout: float = 15.0) -> list[dict[str, Any]]:
        deadline = time.monotonic() + timeout
        while len(self.spans) < n and time.monotonic() < deadline:
            time.sleep(0.05)
        return list(self.spans)


def _decode(span, resource_attrs: dict) -> dict[str, Any]:
    attrs = {}
    for kv in span.attributes:
        v = kv.value
        attrs[kv.key] = getattr(v, v.WhichOneof("value")) if v.WhichOneof("value") else None
    return {
        "trace_id": span.trace_id.hex(),
        "span_id": span.span_id.hex(),
        "parent_span_id": span.parent_span_id.hex(),
        "name": span.name,
        "start": span.start_time_unix_nano,
        "end": span.end_time_unix_nano,
        "status": span.status.code,
        "attributes": attrs,
        "resource": resource_attrs,
    }


@pytest.fixture(scope="session")
def collector() -> Iterator[Collector]:
    port = free_port()
    col = Collector(port)

    async def traces(request: Request) -> Response:
        req = ExportTraceServiceRequest()
        req.ParseFromString(await request.body())
        for rs in req.resource_spans:
            res = {kv.key: kv.value.string_value for kv in rs.resource.attributes}
            for ss in rs.scope_spans:
                col.spans.extend(_decode(s, res) for s in ss.spans)
        return Response(b"", media_type="application/x-protobuf")

    server = _serve_in_thread(
        Starlette(routes=[Route("/v1/traces", traces, methods=["POST"])]), port
    )
    yield col
    server.should_exit = True


@dataclass
class Mock:
    port: int
    app: Any

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"


@pytest.fixture(scope="session")
def mock_provider() -> Iterator[Mock]:
    port = free_port()
    app = mock_upstream.create_app()
    server = _serve_in_thread(app, port)
    yield Mock(port, app)
    server.should_exit = True


@dataclass
class Proxy:
    url: str
    key: str
    upstream_port: int
    proc: subprocess.Popen
    log: Path

    def headers(self, fmt: str = "openai", **extra: str) -> dict[str, str]:
        auth = (
            {"x-api-key": self.key}
            if fmt == "anthropic"
            else {"authorization": f"Bearer {self.key}"}
        )
        return {**auth, **extra}

    def post(self, path: str, body: dict, fmt: str | None = None, timeout: float = 30, **headers):
        fmt = fmt or ("anthropic" if path.endswith("/messages") else "openai")
        return httpx.post(
            f"{self.url}{path}", json=body, headers=self.headers(fmt, **headers), timeout=timeout
        )


def _start_proxy(
    tmp: Path,
    *,
    mode: str,
    collector_url: str,
    settings: dict[str, Any],
    env: dict[str, str] | None = None,
    offline: bool = False,
    callbacks: bool = True,
) -> Proxy:
    port, upstream_port = free_port(), free_port()
    key = "sk-tt-" + secrets.token_hex(16)
    full_env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("TELLTALE") and k not in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY")
    }
    full_env.update(
        TELLTALE__PROXY__MASTER_KEY=key,
        TELLTALE__COLLECTOR__OTLP_HTTP=collector_url,
        OTEL_BSP_SCHEDULE_DELAY="100",
        **(env or {}),
    )
    args = ["--set", f"proxy.mode={mode}", "--set", f"proxy.upstream_port={upstream_port}"]
    for k, v in settings.items():
        args += ["--set", f"proxy.{k}={v}"]
    if not callbacks:
        template = tmp / "litellm-nocallback.yaml"
        from telltale_proxy.serve import default_template

        text = default_template().read_text()
        template.write_text(
            text.replace("  callbacks: telltale_proxy.callback.proxy_handler_instance\n", "")
        )
        args += ["--litellm-config", str(template)]
    if offline:
        args.append("--offline")
    log = tmp / f"proxy-{port}.log"
    proc = subprocess.Popen(  # noqa: S603
        [sys.executable, "-m", "telltale_proxy", "serve", "--port", str(port), *args],
        env=full_env,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
        cwd=tmp,
    )
    url = f"http://127.0.0.1:{port}"
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"proxy exited {proc.returncode}:\n{log.read_text()[-3000:]}")
        try:
            if httpx.get(f"{url}/health/liveliness", timeout=1).status_code == 200:
                return Proxy(url, key, upstream_port, proc, log)
        except httpx.HTTPError:
            pass
        time.sleep(0.25)
    proc.kill()
    raise RuntimeError(f"proxy did not start:\n{log.read_text()[-3000:]}")


@pytest.fixture
def start_proxy(tmp_path, collector) -> Iterator[Callable[..., Proxy]]:
    procs: list[Proxy] = []

    def factory(mode: str, **kw: Any) -> Proxy:
        kw.setdefault("collector_url", collector.url)
        proxy = _start_proxy(tmp_path, mode=mode, settings=kw.pop("settings", {}), **kw)
        procs.append(proxy)
        return proxy

    yield factory
    for p in procs:
        p.proc.terminate()
        try:
            p.proc.wait(10)
        except subprocess.TimeoutExpired:
            p.proc.kill()


MOCK_PROVIDER_ENV = {"ANTHROPIC_API_KEY": "mock-anthropic-key", "OPENAI_API_KEY": "mock-openai-key"}


@pytest.fixture
def via_mock(mock_provider) -> dict[str, Any]:
    """kwargs for ``start_proxy`` that point live/record mode at the mock provider."""
    return {
        "settings": {"anthropic_base": mock_provider.url, "openai_base": f"{mock_provider.url}/v1"},
        "env": dict(MOCK_PROVIDER_ENV),
    }
