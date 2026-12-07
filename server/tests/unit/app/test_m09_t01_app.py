"""M09-T01 extras: dashboard serving (SPA fallback) and routers plugged in by other packages
(M11's Claude Code OTel receiver)."""

from __future__ import annotations

import importlib
from pathlib import Path

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient

from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client, settings_for

# ``telltale_server.app.main`` the module (the package re-exports a ``main`` function).
app_main = importlib.import_module("telltale_server.app.main")


def _static(tmp_path: Path) -> Path:
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text("<html>dashboard</html>", encoding="utf-8")
    (static / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return static


def test_M09_T01_dashboard_spa_fallback(tmp_path: Path) -> None:
    """M09-T01 (extra): built dashboard served at /, page URLs get index.html; API paths and
    missing assets still 404."""
    s = settings_for(tmp_path / "s.duckdb", static_dir=str(_static(tmp_path)))
    with TestClient(create_app(s, decide=down_decide_client(s))) as c:
        assert "dashboard" in c.get("/").text
        assert c.get("/assets/app.js").text == "console.log(1)"
        page = c.get("/findings/fd_123")
        assert page.status_code == 200 and "dashboard" in page.text
        assert c.get("/sessions").status_code == 200
        assert c.get("/assets/missing.js").status_code == 404
        assert c.get("/api/nope").status_code == 404
        assert c.get("/api/health").json()["status"] == "ok"


def test_M09_T01_no_static_dir_no_dashboard(client: TestClient) -> None:
    """M09-T01 (extra): without server/static the server still runs (API only)."""
    assert client.get("/").status_code == 404
    assert client.get("/api/health").status_code == 200


def test_M09_T01_plugin_router_mounted(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """M09-T01 (extra): a router factory from another package (entry point
    ``telltale.server.routers`` or M11's module) is mounted with the ingest service; a
    broken factory is skipped without stopping the server."""
    seen: list[object] = []

    def good(ingest: object) -> APIRouter:
        router = APIRouter()

        @router.get("/v1/test-plugin")
        def ping() -> dict[str, bool]:
            seen.append(ingest.storage)  # type: ignore[attr-defined]  # forwards to IngestService
            return {"ok": True}

        return router

    def broken(ingest: object) -> APIRouter:
        raise RuntimeError("boom")

    monkeypatch.setattr(
        app_main, "_extra_router_factories", lambda: [("good", good), ("broken", broken)]
    )
    s = settings_for(tmp_path / "p.duckdb")
    with TestClient(create_app(s, decide=down_decide_client(s))) as c:
        assert c.get("/v1/test-plugin").json() == {"ok": True}
        assert c.get("/api/health").status_code == 200
    assert seen


def test_M09_T01_router_discovery_guarded() -> None:
    """M09-T01 (extra): discovery never raises when M11's package is absent."""
    factories = app_main._extra_router_factories()
    assert all(callable(f) for _, f in factories)
