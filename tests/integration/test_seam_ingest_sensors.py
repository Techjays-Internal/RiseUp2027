"""Cross-module seam: M03 ingest + storage -> M04 sensor engine.

Every fixture goes through the real ingest path (normalise, redact, split payloads, store in
DuckDB). Sensor contexts are then rebuilt only from what storage returns, and the engine's
findings must match the fixture's expected file. This proves the stored representation is
exactly what the sensors need (DECISIONS.md "Integration suite").
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_core.canary import load_canaries
from telltale_core.config import load_config
from telltale_core.manifest import load_manifest
from telltale_sensors.compare import compare, expected_path_for
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import build_contexts
from telltale_server.ingest.service import IngestService
from telltale_server.storage.duckdb_store import DuckDBStorage

ROOT = Path(__file__).resolve().parents[2]
# Fixture endpoint names come from a manifest, as in production (DECISIONS.md M06-Q3).
MANIFEST = load_manifest(ROOT / "fixtures" / "otlp" / "manifest.yaml")
FIXTURES = sorted((ROOT / "fixtures" / "otlp").glob("*.json"))


@pytest.fixture()
def service(tmp_path: Path):
    storage = DuckDBStorage(tmp_path / "seam.duckdb")
    storage.open()
    try:
        yield IngestService(storage, settings=load_config())
    finally:
        storage.close()


def _ingest(service: IngestService, path: Path) -> list[str]:
    doc = json.loads(path.read_text())
    if isinstance(doc, list):
        result = service.ingest_hooks_sync(doc)
    else:
        result = service.ingest_otlp_sync(path.read_bytes(), "application/json")
    return list(result.span_ids)


def _stored_contexts(service: IngestService, span_ids: list[str]):
    storage = service.storage
    sessions = {storage.get_span(sid).session_id for sid in span_ids}
    pairs = []
    for session_id in sorted(sessions):
        for span in storage.session_spans(session_id):
            payload = storage.get_payload(span.payload_hash) if span.payload_hash else None
            pairs.append((span, payload))
    return list(build_contexts(pairs, MANIFEST)), sessions


@pytest.mark.parametrize("fixture", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_stored_spans_produce_expected_findings(service: IngestService, fixture: Path) -> None:
    span_ids = _ingest(service, fixture)
    assert span_ids, "ingest stored nothing"
    contexts, sessions = _stored_contexts(service, span_ids)

    with Engine(manifest=MANIFEST) as engine:
        engine.process_many(contexts)
        views = [g.view() for g in engine.findings()]
        installed = engine.sensors

    result = compare(
        views,
        expected_path_for(fixture),
        installed_sensors=installed,
        counts={"sessions": len(sessions), "spans": len(contexts)},
    )
    assert not result.missing and not result.unexpected and not result.count_mismatches, result.diff


@pytest.mark.parametrize("fixture", FIXTURES, ids=[p.stem for p in FIXTURES])
def test_no_raw_canary_survives_the_round_trip(service: IngestService, fixture: Path) -> None:
    span_ids = _ingest(service, fixture)
    contexts, _ = _stored_contexts(service, span_ids)
    blob = json.dumps([c.model_dump(mode="json") for c in contexts])
    for kind, value in load_canaries().items():
        assert value not in blob, f"raw {kind} canary reached sensor input"


def test_weakened_seam_is_detected(service: IngestService) -> None:
    """The seam test must be able to fail: dropping stored payloads loses the expected
    findings for content-based sensors (secret leak, destructive), and compare reports it."""
    for name in ("secret_leak", "destructive"):
        fixture = ROOT / "fixtures" / "otlp" / f"{name}.json"
        span_ids = _ingest(service, fixture)
        contexts, sessions = _stored_contexts(service, span_ids)
        stripped = [c.model_copy(update={"payload": None}) for c in contexts]
        for ctx in stripped:
            ctx.span.attributes.pop("telltale.redactions", None)
        with Engine() as engine:
            engine.process_many(stripped)
            views = [g.view() for g in engine.findings()]
            installed = engine.sensors
        result = compare(views, expected_path_for(fixture), installed_sensors=installed)
        assert result.missing, f"{name}: weakened pipeline still matched; the seam test is blind"
