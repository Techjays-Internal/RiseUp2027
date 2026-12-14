"""Shared fixtures for M11: a REAL M03 ingest server (router + IngestService + DuckDB) served
over HTTP by uvicorn in a thread, so ``telltale-hook`` posts to it exactly as in production.
"""

from __future__ import annotations

import json
import socket
import threading
import time
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[3]
DATA = Path(__file__).resolve().parent / "data"
HOOKS_FIXTURE = REPO / "fixtures" / "otlp" / "claude_code_hooks.json"
VENV_BIN = REPO / ".venv" / "bin"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LiveIngest:
    """M03's ingest router (plus M11's OTel router) on a real port over a temp DuckDB file."""

    def __init__(self, db: Path, port: int | None = None, otel: bool = True):
        from telltale_core.config import load_config
        from telltale_server.storage import AsyncioSpanQueue, DuckDBStorage

        self.db = db
        self.port = port or free_port()
        self.settings = load_config(overrides={"storage": {"url": str(db)}})
        self.storage = DuckDBStorage(db)
        self.storage.open()
        from telltale_server.ingest import IngestService

        self.service = IngestService(self.storage, AsyncioSpanQueue(100_000), self.settings)
        self.otel = otel
        self._server = None
        self._thread: threading.Thread | None = None
        self.requests: list[tuple[str, Any]] = []

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def _app(self):
        from fastapi import FastAPI, Request

        from telltale_server.ingest import create_ingest_router

        app = FastAPI()

        @app.middleware("http")
        async def record(request: Request, call_next):
            body = await request.body()
            try:
                self.requests.append((request.url.path, json.loads(body or b"null")))
            except ValueError:
                self.requests.append((request.url.path, None))
            return await call_next(request)

        app.include_router(create_ingest_router(self.service))
        if self.otel:
            from telltale_claude_code.otel import create_claude_code_otel_router

            app.include_router(create_claude_code_otel_router(self.service))
        return app

    def start(self) -> LiveIngest:
        import uvicorn

        config = uvicorn.Config(
            self._app(), host="127.0.0.1", port=self.port, log_level="error", lifespan="off"
        )
        self._server = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._server.run, daemon=True)
        self._thread.start()
        deadline = time.monotonic() + 10
        while not self._server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("ingest server did not start")
            time.sleep(0.01)
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
            assert self._thread is not None
            self._thread.join(10)
            self._server = None

    def close(self) -> None:
        self.stop()
        self.storage.close()

    # --- queries ---------------------------------------------------------------------------

    def spans(self, session_id: str | None = None) -> list[dict[str, Any]]:
        where, params = ("WHERE session_id = ?", [session_id]) if session_id else ("", [])
        return self.storage.query(
            f"SELECT * FROM spans {where} ORDER BY started_at, span_id", params
        )

    def endpoint_names(self) -> list[str]:
        return sorted(r["name"] for r in self.storage.query("SELECT name FROM endpoints"))

    def payload(self, payload_hash: str | None):
        return self.storage.get_payload(payload_hash) if payload_hash else None


@pytest.fixture
def live_ingest(tmp_path):
    srv = LiveIngest(tmp_path / "ingest.duckdb").start()
    try:
        yield srv
    finally:
        srv.close()


@pytest.fixture
def hook_payloads() -> list[dict[str, Any]]:
    return json.loads(HOOKS_FIXTURE.read_text(encoding="utf-8"))


@pytest.fixture
def spool(tmp_path) -> Path:
    return tmp_path / "spool"


class Helpers:
    REPO = REPO
    DATA = DATA
    VENV_BIN = VENV_BIN
    free_port = staticmethod(free_port)
    LiveIngest = LiveIngest


@pytest.fixture
def h() -> type[Helpers]:
    return Helpers
