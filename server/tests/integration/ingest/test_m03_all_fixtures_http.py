"""M03 integration: every fixture through the HTTP routes into one DuckDB file."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient

from telltale_core.config import load_config
from telltale_server.ingest import IngestService, create_ingest_router
from telltale_server.storage import AsyncioSpanQueue, DuckDBStorage

FIXTURES = Path(__file__).resolve().parents[4] / "fixtures" / "otlp"


def test_M03_T02_extra_all_fixtures_one_database_then_reopen(tmp_path):
    """Extra (M03-T02-G1 end to end): all fixtures into one file DB via HTTP; totals match the
    expected files, re-delivery adds nothing, and the data survives a reopen."""
    db = tmp_path / "all.duckdb"
    settings = load_config(overrides={"storage": {"url": str(db)}})
    expected_spans = expected_sessions = 0
    with DuckDBStorage(db) as storage:
        svc = IngestService(storage, AsyncioSpanQueue(10_000), settings)
        app = FastAPI()
        app.include_router(create_ingest_router(svc))
        with TestClient(app) as client:
            for _ in range(2):  # second round is pure re-delivery
                for path in sorted(FIXTURES.glob("*.json")):
                    data = json.loads(path.read_text())
                    route = "/ingest/hook" if isinstance(data, list) else "/ingest/otlp"
                    assert client.post(route, json=data).status_code in (200, 202)
        for path in sorted(FIXTURES.glob("*.expected.yaml")):
            counts = yaml.safe_load(path.read_text())["counts"]
            expected_spans += counts["spans"]
            expected_sessions += counts["sessions"]
        assert svc.queue.size() == expected_spans
    with DuckDBStorage(db, read_only=True) as ro:
        counts = ro.counts()
        assert counts["spans"] == expected_spans
        assert counts["sessions"] == expected_sessions
        assert ro.coverage()["custom-agent"]["coverage"] == 0.75


def test_M03_extra_module_demo_runs(tmp_path, capsys):
    """Extra: the module demo ingests all fixtures and prints the summary lines."""
    from telltale_server.ingest.demo import main

    assert main(["--fixtures", str(FIXTURES), "--db", str(tmp_path / "demo.duckdb")]) == 0
    out = capsys.readouterr().out
    assert "ingested 9 fixtures" in out
    assert "proxy↔sdk matched 3/4 → coverage 0.75" in out
