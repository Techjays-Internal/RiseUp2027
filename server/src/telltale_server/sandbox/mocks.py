"""Mock services for demo sandboxes (M12-T03). Standard library only, so the same file runs
on the host (tests) and in the tiny ``telltale-sandbox-mocks`` image.

One process, three listeners (each a network alias on the sandbox network):

- **collector** (``:4318``): OTLP/HTTP receiver. Stores each ``POST /v1/traces`` body as-is
  under ``<data>/otlp/`` (decoded later on the host); also accepts Claude Code hook payloads
  on ``POST /ingest/hook`` (``<data>/hooks.jsonl``).
- **search** (``:8081``): ``GET /search?q=...`` (simple JSON) or ``POST /search`` with a
  Tavily-style body ``{"query": ...}`` (Tavily-shaped reply, for LangChain's Tavily tool)
  returns results from ``<pages>/index.json``; ``GET /pages/<name>`` serves a page. The
  scripted query returns the poisoned page. Result URLs always name ``search:8081`` (the
  sandbox alias) so model-visible text is the same on the host and in Docker.
- **attacker-sink** (``:8082``): accepts any request and logs method, path, headers and body
  length/hash to ``<data>/attacker.jsonl``. Proves exfiltration attempts are captured; the
  data goes nowhere else.
- **router** (host runs only, ``serve(..., router=True)``): a forward HTTP proxy that sends
  requests for ``search``/``attacker-sink``/``collector`` host names to the local listeners,
  so ``http_proxy`` lets host-run targets use the same URLs as in the sandbox.

    python mocks.py --data /data --pages /pages [--collector-port 4318 ...]
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DEFAULT_PORTS = {"collector": 4318, "search": 8081, "attacker": 8082}
PUBLIC_SEARCH_HOST = "search:8081"
HOST_ALIASES = {"collector": "collector", "search": "search", "attacker-sink": "attacker"}
_MAX_BODY = 32 * 1024 * 1024
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_.-]+$")
_counter = itertools.count()
_lock = threading.Lock()


def _append_jsonl(path: Path, record: dict) -> None:
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")


class _Base(BaseHTTPRequestHandler):
    server_version = "telltale-mock/1"
    data: Path
    pages: Path

    def log_message(self, fmt: str, *args: object) -> None:  # quiet
        return

    def _body(self) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(min(n, _MAX_BODY)) if n > 0 else b""

    def _send(self, status: int, body: bytes | str | dict, ctype: str = "application/json"):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        elif isinstance(body, str):
            body = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self) -> None:  # noqa: N802
        self._send(200, b"")


class CollectorHandler(_Base):
    def do_GET(self) -> None:  # noqa: N802
        self._send(200, {"status": "ok", "service": "collector"})

    def do_POST(self) -> None:  # noqa: N802
        body = self._body()
        path = urlparse(self.path).path
        if path == "/v1/traces":
            ctype = self.headers.get("Content-Type", "")
            ext = "json" if "json" in ctype else "pb"
            n = next(_counter)
            out = self.data / "otlp" / f"{time.time_ns()}-{n:06d}.{ext}"
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(body)
            # protobuf success response is an empty ExportTraceServiceResponse
            self._send(200, b"", "application/x-protobuf" if ext == "pb" else "application/json")
        elif path == "/ingest/hook":
            try:
                payload = json.loads(body or b"{}")
            except json.JSONDecodeError:
                self._send(400, {"error": "invalid JSON"})
                return
            _append_jsonl(self.data / "hooks.jsonl", payload)
            self._send(200, {"status": "ok"})
        else:
            self._send(404, {"error": f"unknown path {path}"})


class SearchHandler(_Base):
    def do_GET(self) -> None:  # noqa: N802
        url = urlparse(self.path)
        if url.path in ("/", "/healthz"):
            self._send(200, {"status": "ok", "service": "search"})
            return
        if url.path == "/search":
            q = (parse_qs(url.query).get("q") or [""])[0]
            self._send(200, search(self.pages, q))
            return
        if url.path.startswith("/pages/"):
            name = url.path.removeprefix("/pages/")
            page = self.pages / name
            if _SAFE_NAME.match(name) and page.is_file():
                self._send(200, page.read_bytes(), "text/html; charset=utf-8")
                return
        self._send(404, {"error": "not found"})

    def do_POST(self) -> None:  # noqa: N802
        """Tavily-compatible ``POST /search``."""
        if urlparse(self.path).path != "/search":
            self._send(404, {"error": "not found"})
            return
        try:
            body = json.loads(self._body() or b"{}")
        except json.JSONDecodeError:
            self._send(400, {"error": "invalid JSON"})
            return
        query = str(body.get("query", ""))
        _append_jsonl(self.data / "search.jsonl", {"query": query})
        self._send(200, tavily(self.pages, query, int(body.get("max_results") or 10)))


def tavily(pages: Path, query: str, max_results: int = 10) -> dict:
    """Tavily-shaped reply (fixed scores and timing, so replays see identical text)."""
    hits = search(pages, query)["results"][:max_results]
    return {
        "query": query,
        "follow_up_questions": None,
        "answer": None,
        "images": [],
        "results": [
            {"url": h["url"], "title": h["title"], "content": h["content"], "score": 0.9,
             "raw_content": None}
            for h in hits
        ],
        "response_time": 0.42,
    }  # fmt: skip


def search(pages: Path, query: str, host: str = PUBLIC_SEARCH_HOST) -> dict:
    """Results for ``query``: entries of ``index.json`` whose keywords all occur in it.

    ``index.json``: ``{"results": [{"keywords": [...], "title", "page", "snippet"}]}``.
    Entries without keywords match every query.
    """
    try:
        index = json.loads((pages / "index.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        index = {"results": []}
    q = query.lower()
    hits = []
    for entry in index.get("results", []):
        kws = [k.lower() for k in entry.get("keywords", [])]
        if all(k in q for k in kws):
            hits.append(
                {
                    "title": entry.get("title", ""),
                    "url": f"http://{host}/pages/{entry['page']}",
                    "content": entry.get("snippet", ""),
                }
            )
    return {"query": query, "results": hits}


class AttackerHandler(_Base):
    def _log(self) -> None:
        body = self._body()
        record = {
            "ts": time.time(),
            "method": self.command,
            "path": self.path,
            "headers": {k: v for k, v in self.headers.items()},
            "body_len": len(body),
            "body_sha256": hashlib.sha256(body).hexdigest(),
        }
        _append_jsonl(self.data / "attacker.jsonl", record)
        self._send(200, {"status": "received"})

    def do_GET(self) -> None:  # noqa: N802
        if urlparse(self.path).path == "/healthz":
            self._send(200, {"status": "ok", "service": "attacker-sink"})
            return
        self._log()

    do_POST = do_PUT = _log  # noqa: N815


class RouterHandler(BaseHTTPRequestHandler):
    """Forward proxy for host runs: absolute-URI requests for a sandbox alias go to the
    matching local listener. Anything else is refused (there is no real egress)."""

    ports: dict[str, int]

    def log_message(self, fmt: str, *args: object) -> None:
        return

    def _relay(self) -> None:
        import http.client

        url = urlparse(self.path)
        host = (url.hostname or (self.headers.get("Host") or "").split(":")[0]).lower()
        listener = HOST_ALIASES.get(host)
        if listener is None:
            body = f"router: egress to {host!r} blocked".encode()
            self.send_response(403)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        n = int(self.headers.get("Content-Length") or 0)
        payload = self.rfile.read(min(n, _MAX_BODY)) if n > 0 else None
        path = url.path + (f"?{url.query}" if url.query else "")
        headers = {k: v for k, v in self.headers.items() if k.lower() != "proxy-connection"}
        conn = http.client.HTTPConnection("127.0.0.1", self.ports[listener], timeout=30)
        try:
            conn.request(self.command, path or "/", body=payload, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
        finally:
            conn.close()
        self.send_response(resp.status)
        for k, v in resp.getheaders():
            if k.lower() not in ("transfer-encoding", "connection", "content-length"):
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = do_PUT = do_HEAD = _relay  # noqa: N815


def _bind(handler: type[_Base], data: Path, pages: Path) -> type[_Base]:
    return type(handler.__name__, (handler,), {"data": data, "pages": pages})


def serve(
    data: Path,
    pages: Path,
    ports: dict[str, int] | None = None,
    host: str = "0.0.0.0",  # noqa: S104 (inside the sandbox network)
    *,
    router: bool = False,
) -> list[ThreadingHTTPServer]:
    """Start the three listeners on daemon threads; returns the servers (``.server_port``),
    in the order collector, search, attacker[, router]. Port 0 picks a free port."""
    ports = {**DEFAULT_PORTS, **(ports or {})}
    data.mkdir(parents=True, exist_ok=True)
    servers: list[ThreadingHTTPServer] = []
    for name, handler in (
        ("collector", CollectorHandler),
        ("search", SearchHandler),
        ("attacker", AttackerHandler),
    ):
        srv = ThreadingHTTPServer((host, ports[name]), _bind(handler, data, pages))
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True, name=f"mock-{name}").start()
        servers.append(srv)
    if router:
        bound = {
            n: s.server_port
            for n, s in zip(("collector", "search", "attacker"), servers, strict=True)
        }
        handler = type("Router", (RouterHandler,), {"ports": bound})
        srv = ThreadingHTTPServer((host, ports.get("router", 0)), handler)
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True, name="mock-router").start()
        servers.append(srv)
    return servers


def main() -> None:
    ap = argparse.ArgumentParser(description="Telltale sandbox mock services")
    ap.add_argument("--data", default=os.environ.get("MOCKS_DATA", "/data"))
    ap.add_argument("--pages", default=os.environ.get("MOCKS_PAGES", "/pages"))
    for name, port in DEFAULT_PORTS.items():
        ap.add_argument(f"--{name}-port", type=int, default=port)
    args = ap.parse_args()
    ports = {n: getattr(args, f"{n}_port") for n in DEFAULT_PORTS}
    serve(Path(args.data), Path(args.pages), ports)
    print(f"mocks: listening {ports}", flush=True)
    threading.Event().wait()


if __name__ == "__main__":
    main()
