"""Fixtures for M09 API tests: a real server (M03 storage/ingest, M04 engine, M05 client
with the decision service down) loaded with every OTLP/hook fixture, raw canaries restored."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from telltale_core.models import EndpointRecord, Position, ScanReport
from telltale_server.app import create_app
from telltale_server.app.testing import (
    down_decide_client,
    fixture_files,
    fixture_route,
    settings_for,
    wait_drained,
    with_raw_canaries,
)


def make_scan(scan_id: str = "sc_test1", repo_id: str = "support-agent", **extra) -> ScanReport:
    now = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    endpoint = EndpointRecord(
        endpoint_id="ep_scan01",
        repo_id=repo_id,
        name="support-agent › search_orders",
        position=Position.JUNCTION,
        kind="tool",
        file="src/tools.py",
        symbol="search_orders",
        sensor_profile=["secret_leak"],
    )
    data = {
        "scan_id": scan_id,
        "repo_id": repo_id,
        "commit_sha": "a3f9c2",
        "type": "full",
        "status": "succeeded",
        "started_at": now,
        "finished_at": now,
        "coverage_before": 0.0,
        "coverage_after": 1.0,
        "endpoints": [endpoint],
        **extra,
    }
    return ScanReport(**data)


def ingest_all_fixtures(client: TestClient) -> None:
    for fixture in fixture_files():
        route, body = fixture_route(fixture)
        resp = client.post(route, json=with_raw_canaries(body))
        assert resp.status_code in (200, 202), resp.text
    wait_drained(client, timeout=10)


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    s = settings_for(tmp_path / "api.duckdb")
    decide = down_decide_client(s)
    with TestClient(create_app(s, decide=decide)) as c:
        yield c
    decide.close()


@pytest.fixture(scope="module")
def loaded(tmp_path_factory: pytest.TempPathFactory) -> Iterator[TestClient]:
    """One server per test module with all fixtures ingested and one imported scan."""
    s = settings_for(tmp_path_factory.mktemp("api") / "loaded.duckdb")
    decide = down_decide_client(s)
    with TestClient(create_app(s, decide=decide)) as c:
        ingest_all_fixtures(c)
        resp = c.post("/api/scans/import", content=make_scan().model_dump_json())
        assert resp.status_code == 201, resp.text
        yield c
    decide.close()
