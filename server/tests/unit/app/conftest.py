"""Fixtures for M09 app tests: a real server app (M03 storage/ingest, M04 engine, M05 client
with the decision service down) on a temp DuckDB file."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client, settings_for


@pytest.fixture()
def settings(tmp_path: Path):
    return settings_for(tmp_path / "server.duckdb")


@pytest.fixture()
def client(settings) -> Iterator[TestClient]:
    decide = down_decide_client(settings)
    app = create_app(settings, decide=decide)
    with TestClient(app) as c:
        yield c
    decide.close()
