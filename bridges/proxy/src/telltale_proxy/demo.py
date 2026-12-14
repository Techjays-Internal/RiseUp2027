"""``make demo-M02``: record a call through the proxy, replay it offline, show a strict 404.

Everything is local: a mock provider, a tiny OTLP receiver (to print the L0 span) and the
real proxy (``python -m telltale_proxy serve``) as a subprocess. No API key, no internet.
"""

from __future__ import annotations

import os
import re
import secrets
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import httpx
import uvicorn
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from telltale_core import schema
from telltale_proxy import mock_upstream
from telltale_proxy.cassette import Cassette
from telltale_proxy.settings import internal_key
from telltale_proxy.testing import anthropic_body

ROOT = Path(__file__).resolve().parents[4]
CASSETTE = Path("fixtures/scenarios/_demo/cassette.jsonl")
TRACEPARENT = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
PROMPT = "Summarise the release notes for v2.3 in two sentences."


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _thread_server(app, port: int) -> uvicorn.Server:
    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error", loop="asyncio")
    )
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.02)
    return server


def _collector(spans: list[dict]) -> Starlette:
    async def traces(request: Request) -> Response:
        req = ExportTraceServiceRequest()
        req.ParseFromString(await request.body())
        for rs in req.resource_spans:
            for ss in rs.scope_spans:
                for sp in ss.spans:
                    attrs = {}
                    for kv in sp.attributes:
                        which = kv.value.WhichOneof("value")
                        attrs[kv.key] = getattr(kv.value, which) if which else None
                    spans.append({"trace_id": sp.trace_id.hex(), "attributes": attrs})
        return Response(b"")

    return Starlette(routes=[Route("/v1/traces", traces, methods=["POST"])])


def _line(label: str, text: str) -> None:
    print(f"{label} {'.' * max(3, 20 - len(label))} {text}", flush=True)


class _Proxy:
    def __init__(self, port: int, key: str, collector: str, mode: str, extra: list[str], env):
        self.url = f"http://127.0.0.1:{port}"
        self.key = key
        self.upstream_port = _free_port()
        args = [
            sys.executable, "-m", "telltale_proxy", "serve", "--port", str(port),
            "--set", f"proxy.mode={mode}", "--set", f"proxy.upstream_port={self.upstream_port}",
            "--set", f"proxy.cassette={CASSETTE}", *extra,
        ]  # fmt: skip
        full_env = {k: v for k, v in os.environ.items() if not k.startswith("TELLTALE")}
        full_env.update(
            TELLTALE__PROXY__MASTER_KEY=key,
            TELLTALE__COLLECTOR__OTLP_HTTP=collector,
            OTEL_BSP_SCHEDULE_DELAY="100",
            **env,
        )
        self.log = Path(os.environ.get("TMPDIR", "/tmp")) / f"telltale-demo-m02-{port}.log"
        self.proc = subprocess.Popen(  # noqa: S603
            args, env=full_env, stdout=self.log.open("w"), stderr=subprocess.STDOUT
        )
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            if self.proc.poll() is not None:
                raise SystemExit(f"proxy exited:\n{self.log.read_text()[-2000:]}")
            try:
                if httpx.get(f"{self.url}/health/liveliness", timeout=1).status_code == 200:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.25)
        self.stop()
        raise SystemExit("proxy did not start")

    def call(self, body: dict, **headers: str) -> httpx.Response:
        return httpx.post(
            f"{self.url}/v1/messages",
            json=body,
            headers={"x-api-key": self.key, **headers},
            timeout=30,
        )

    def stop(self) -> None:
        self.proc.terminate()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def _wait_span(spans: list[dict], start: int, timeout: float = 10) -> dict | None:
    deadline = time.monotonic() + timeout
    while len(spans) <= start and time.monotonic() < deadline:
        time.sleep(0.05)
    return spans[start] if len(spans) > start else None


def _p95(samples: list[float]) -> float:
    return statistics.quantiles(samples, n=20)[18]


def main() -> int:
    os.chdir(ROOT)
    from telltale_core.config import load_config

    port = urlparse(load_config(check_implemented=False).proxy.url).port or 4000
    if not _port_free(port):
        port = _free_port()
    spans: list[dict] = []
    collector_port, mock_port = _free_port(), _free_port()
    _thread_server(_collector(spans), collector_port)
    _thread_server(mock_upstream.create_app(), mock_port)
    collector = f"http://127.0.0.1:{collector_port}"
    mock = f"http://127.0.0.1:{mock_port}"
    key = "sk-demo-" + secrets.token_hex(16)
    CASSETTE.parent.mkdir(parents=True, exist_ok=True)
    CASSETTE.unlink(missing_ok=True)

    proxy = _Proxy(
        port,
        key,
        collector,
        "record",
        ["--set", f"proxy.anthropic_base={mock}"],
        {"ANTHROPIC_API_KEY": "mock-provider-key"},
    )
    _line("proxy", f"up on :{port} (mode=record, upstream=mock)")
    body = anthropic_body(PROMPT)
    live = proxy.call(body, traceparent=TRACEPARENT, **{"X-Session-Id": "demo-m02"})
    span = _wait_span(spans, 0)
    a = span["attributes"] if span else {}
    trace = (span or {}).get("trace_id", "")
    _line(
        "call 1",
        f"{live.status_code}  span {a.get(schema.TELLTALE_CAPTURE_LAYER)} "
        f"model={a.get(schema.GEN_AI_REQUEST_MODEL)} in={a.get(schema.GEN_AI_USAGE_INPUT_TOKENS)} "
        f"out={a.get(schema.GEN_AI_USAGE_OUTPUT_TOKENS)} trace={trace[:4]}…",
    )
    proxy.stop()
    n = len(Cassette.load(CASSETTE))
    _line("cassette", f"{CASSETTE} ({n} entr{'y' if n == 1 else 'ies'})")

    proxy = _Proxy(port, key, collector, "replay", ["--offline"], {})
    _line("proxy", "restarted (mode=replay, network off)")
    before = len(spans)
    again = proxy.call(body, **{"X-Session-Id": "demo-m02"})
    span = _wait_span(spans, before)
    same = "identical response" if again.json() == live.json() else "DIFFERENT response"
    replay_flag = str((span or {}).get("attributes", {}).get(schema.TELLTALE_REPLAY)).lower()
    _line("call 1 (replay)", f"{again.status_code}  {same}  span L0 replay={replay_flag}")
    miss = proxy.call(anthropic_body("A question nobody recorded."))
    found = re.search(r"request key ([0-9a-f]{64})", miss.text)
    _line("unknown request", f"{miss.status_code} key={found.group(1)[:4] if found else '?'}…")

    # Proxy overhead (technical doc target: < 20 ms p95, replay mode, proxy vs direct).
    direct_url = f"http://127.0.0.1:{proxy.upstream_port}/v1/messages"
    upstream_key = internal_key(key) or ""
    via, direct = [], []
    for i in range(70):
        t = time.perf_counter()
        proxy.call(body)
        if i >= 10:
            via.append((time.perf_counter() - t) * 1000)
        t = time.perf_counter()
        httpx.post(direct_url, json=body, headers={"x-api-key": upstream_key}, timeout=10)
        if i >= 10:
            direct.append((time.perf_counter() - t) * 1000)
    overhead = _p95(via) - _p95(direct)
    _line(
        "proxy overhead",
        f"p95 {overhead:.1f} ms (via proxy {_p95(via):.1f}, direct {_p95(direct):.1f})",
    )
    proxy.stop()
    ok = (
        live.status_code == 200
        and again.status_code == 200
        and same == "identical response"
        and miss.status_code == 404
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
