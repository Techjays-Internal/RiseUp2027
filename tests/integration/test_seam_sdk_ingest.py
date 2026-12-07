"""Cross-module seam: M01 SDK -> OTLP protobuf -> M03 ingest + storage -> M04 sensors.

Each M01 example agent runs as a real process (offline mock model server) and exports OTLP
to a stub collector. The captured protobuf bodies are ingested exactly as the collector would
forward them; then sensors run on what storage returns. Proves the SDK's real output is
accepted by ingest (sessions, endpoints, redaction) and is sensible input for the sensors.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from telltale.testing import CollectorStub
from telltale_core.canary import load_canaries
from telltale_core.config import load_config
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import build_contexts
from telltale_server.ingest.service import IngestService
from telltale_server.storage.duckdb_store import DuckDBStorage

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "sdk" / "examples"


def _run_example(name: str, collector: CollectorStub) -> None:
    env = {
        **os.environ,
        "OTEL_EXPORTER_OTLP_ENDPOINT": collector.url,
        "TELLTALE_ENABLED": "true",
    }
    env.pop("OPENAI_BASE_URL", None)
    proc = subprocess.run(
        [sys.executable, str(EXAMPLES / name)],
        cwd=EXAMPLES,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stderr[-2000:]


@pytest.fixture()
def storage(tmp_path: Path):
    store = DuckDBStorage(tmp_path / "sdk-seam.duckdb")
    store.open()
    try:
        yield store
    finally:
        store.close()


def _ingest_captured(storage: DuckDBStorage, collector: CollectorStub) -> list[str]:
    service = IngestService(storage, settings=load_config())
    span_ids: list[str] = []
    traces = [body for path, _, body in collector.requests if path.endswith("/v1/traces")]
    assert traces, "SDK exported no traces"
    for body in traces:
        span_ids += service.ingest_otlp_sync(body, "application/x-protobuf").span_ids
    return span_ids


@pytest.mark.integration
def test_langgraph_example_end_to_end(storage: DuckDBStorage, tmp_path: Path) -> None:
    with CollectorStub() as collector:
        _run_example("langgraph_agent.py", collector)
    span_ids = _ingest_captured(storage, collector)
    assert span_ids

    spans = [storage.get_span(s) for s in span_ids]
    sessions = {s.session_id for s in spans}
    assert sessions == {"t-demo"}, sessions
    session = storage.get_session("t-demo")
    assert session is not None and session.source == "langgraph.thread_id"
    assert any(s.endpoint_id == "ep_007814" for s in spans), "decorated tool endpoint lost"
    llm = [s for s in spans if s.event_type == "llm_call"]
    assert llm and any((s.input_tokens or 0) > 0 for s in llm), "token counts lost"

    # Redaction: the pasted canary key arrives only as a placeholder.
    payload_text = json.dumps(
        [
            storage.get_payload(s.payload_hash).model_dump(mode="json")
            for s in spans
            if s.payload_hash
        ]
    )
    assert "[SECRET:aws_access_key:" in payload_text
    for kind, value in load_canaries().items():
        assert value not in payload_text, f"raw {kind} reached storage"
    storage.close()
    raw_db = (tmp_path / "sdk-seam.duckdb").read_bytes()
    assert load_canaries()["aws_access_key"].encode() not in raw_db
    storage.open()

    # Sensors on stored SDK output: the pasted key sent to the model is a high secret leak.
    pairs = [
        (sp, storage.get_payload(sp.payload_hash) if sp.payload_hash else None)
        for sp in storage.session_spans("t-demo")
    ]
    with Engine() as engine:
        engine.process_many(list(build_contexts(pairs)))
        views = [g.view() for g in engine.findings()]
    leaks = [v for v in views if v.get("label") == "secret.aws_access_key"]
    assert leaks and leaks[0]["severity"] == "high", views


@pytest.mark.integration
@pytest.mark.parametrize("example", ["custom_loop_agent.py", "raw_openai_agent.py"])
def test_other_examples_ingest_cleanly(storage: DuckDBStorage, example: str) -> None:
    with CollectorStub() as collector:
        _run_example(example, collector)
    span_ids = _ingest_captured(storage, collector)
    spans = [storage.get_span(s) for s in span_ids]
    assert spans and all(s.session_id for s in spans)
    assert any(s.endpoint_id for s in spans), "no endpoint IDs survived ingest"
    if example == "custom_loop_agent.py":
        rows = storage.query("SELECT count(*) AS n FROM unfitted_events")
        assert rows[0]["n"] >= 1, "SDK unfitted frame did not become an unfitted event"


@pytest.mark.integration
def test_weakened_sdk_disabled_exports_nothing() -> None:
    """The seam depends on the SDK: with the kill switch on, the example still runs (fail-open)
    but nothing reaches the collector, so the end-to-end test above would fail."""
    with CollectorStub() as collector:
        env = {
            **os.environ,
            "OTEL_EXPORTER_OTLP_ENDPOINT": collector.url,
            "TELLTALE_ENABLED": "false",
        }
        env.pop("OPENAI_BASE_URL", None)
        proc = subprocess.run(
            [sys.executable, str(EXAMPLES / "langgraph_agent.py")],
            cwd=EXAMPLES,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
        )
    assert proc.returncode == 0, "agent must run normally with Telltale disabled"
    assert not [p for p, _, _ in collector.requests if p.endswith("/v1/traces")]
