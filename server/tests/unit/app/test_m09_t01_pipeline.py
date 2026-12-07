"""M09-T01: app wiring and the live sensor worker (ingest → queue → engine → storage)."""

from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from telltale_core.models import EndpointRecord, Reading, Severity
from telltale_sensors.base import BaseSensor
from telltale_sensors.compare import compare, expected_path_for
from telltale_sensors.registry import Registry
from telltale_server.app import create_app
from telltale_server.app.testing import (
    down_decide_client,
    fixture_files,
    fixture_route,
    llm_attrs,
    otlp_doc,
    otlp_span,
    settings_for,
    wait_drained,
    wait_for,
)


def test_M09_T01_G1_posted_fixture_findings_in_storage_within_5s(client: TestClient) -> None:
    """M09-T01-G1: POST a fixture to /ingest/otlp → findings appear in storage within 5 s."""
    route, body = fixture_route(Path(fixture_files()[0]).with_name("secret_leak.json"))
    t0 = time.monotonic()
    resp = client.post(route, json=body)
    assert resp.status_code == 200, resp.text
    storage = client.app.state.rt.storage
    findings = wait_for(lambda: storage.list_findings(session_id="t-demo"), timeout=5.0)
    elapsed = time.monotonic() - t0
    assert elapsed < 5.0
    wait_drained(client)
    findings = storage.list_findings(session_id="t-demo")
    [f] = [f for f in findings if f.label == "secret.aws_access_key"]
    assert f.severity is Severity.HIGH and f.occurrences == 2 and f.step == 3
    readings = storage.list_readings(session_id="t-demo")
    assert {r.sensor for r in readings} >= {"secret_leak", "token_counter"}


@pytest.mark.parametrize("fixture", fixture_files(), ids=lambda p: p.stem)
def test_M09_T01_G1_every_fixture_matches_expected_via_live_pipeline(
    client: TestClient, fixture: Path
) -> None:
    """M09-T01-G1 (extra): every fixture through HTTP ingest + workers gives exactly the
    expected findings (the M04 seam check, but through the live pipeline and storage)."""
    rt = client.app.state.rt
    _seed_fixture_endpoints(rt.storage)
    route, body = fixture_route(fixture)
    resp = client.post(route, json=body)
    assert resp.status_code in (200, 202), resp.text
    wait_drained(client)
    views = client.get("/api/findings", params={"limit": 500}).json()["items"]
    spans = rt.storage.counts()["spans"]
    sessions = rt.storage.counts()["sessions"]
    result = compare(
        views,
        expected_path_for(fixture),
        installed_sensors=rt.engine.sensors,
        counts={"sessions": sessions, "spans": spans},
    )
    assert result.ok, result.diff


def _seed_fixture_endpoints(storage) -> None:  # noqa: ANN001
    """Load the fixture manifest's endpoints into storage, as a scan would in production
    (endpoint names come from the endpoints table; DECISIONS.md M06-Q3)."""
    from telltale_core.manifest import load_manifest, profile_for
    from telltale_core.models import EndpointRecord

    manifest = load_manifest(
        Path(__file__).resolve().parents[4] / "fixtures" / "otlp" / "manifest.yaml"
    )
    for ep in manifest.endpoints:
        storage.upsert_endpoint(
            EndpointRecord(
                endpoint_id=ep.id,
                repo_id=manifest.repo,
                name=ep.name,
                description=ep.description,
                position=ep.position,
                kind=ep.kind,
                file=ep.location.file if ep.location else None,
                symbol=ep.location.symbol if ep.location else None,
                layer=ep.layer,
                data_categories=ep.data_categories,
                sensor_profile=ep.sensors or profile_for(ep.kind, ep.position, ep.data_categories),
                name_source=ep.name_source,
                name_locked=ep.name_locked,
                code_hash=ep.code_hash,
            )
        )


class Crasher(BaseSensor):
    """Raises on spans whose input contains 'boom'."""

    name = "crasher"

    def read(self, ctx):  # noqa: ANN001, ANN201
        if ctx.payload is not None and "boom" in (ctx.payload.input_redacted or ""):
            raise RuntimeError("sensor exploded")
        return [Reading(label="crasher.ok", severity=Severity.INFO, confidence=1.0)]


def test_M09_T01_B1_sensor_crash_worker_continues_error_reading_stored(tmp_path: Path) -> None:
    """M09-T01-B1: a sensor crash on one span → worker continues; error reading stored."""
    settings = settings_for(tmp_path / "crash.duckdb")
    registry = Registry.discover()
    registry.register("crasher", Crasher)
    decide = down_decide_client(settings)
    app = create_app(settings, registry=registry, decide=decide)
    with TestClient(app) as client:
        storage = client.app.state.rt.storage
        storage.upsert_endpoint(
            EndpointRecord(
                endpoint_id="ep_c0ffee",
                repo_id="crash-repo",
                name="crash-agent › llm",
                position="outlet",
                kind="llm",
                sensor_profile=["crasher", "secret_leak"],
            )
        )
        key = "[SECRET:aws_access_key:3305974e]"
        spans = [
            otlp_span(
                f"{i:016x}",
                llm_attrs(
                    "s-crash",
                    text=("boom " if i == 2 else "") + f"use {key} please",
                    **{"telltale.endpoint.id": "ep_c0ffee"},
                ),
                start_s=i,
            )
            for i in range(1, 5)
        ]
        assert client.post("/ingest/otlp", json=otlp_doc(spans)).status_code == 200
        wait_drained(client)
        readings = storage.list_readings(session_id="s-crash")
        errors = [r for r in readings if r.label == "sensor_error"]
        assert len(errors) == 1 and errors[0].span_id == f"{2:016x}"
        assert errors[0].sensor == "crasher" and "RuntimeError" in errors[0].evidence.excerpt
        # the other spans were sensed normally, including secret_leak on the crashed span
        assert sum(r.label == "crasher.ok" for r in readings) == 3
        [f] = storage.list_findings(session_id="s-crash")
        assert f.label == "secret.aws_access_key" and f.occurrences == 4
        # and the worker keeps going afterwards
        more = [otlp_span("00000000000000aa", llm_attrs("s-crash", text="fine"), start_s=9)]
        assert client.post("/ingest/otlp", json=otlp_doc(more)).status_code == 200
        wait_for(lambda: storage.list_readings(span_id="00000000000000aa"))
    decide.close()


def test_M09_T01_B1_storage_failure_retries_span(client: TestClient, monkeypatch) -> None:
    """M09-T01-B1 (extra): a storage error while sensing nacks the span; it is retried."""
    rt = client.app.state.rt
    real = rt.sink.flush
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] == 1:
            rt.sink.discard()
            raise RuntimeError("disk hiccup")
        return real()

    monkeypatch.setattr(rt.sink, "flush", flaky)
    span = otlp_span("00000000000000b1", llm_attrs("s-flaky", text="hi"))
    assert client.post("/ingest/otlp", json=otlp_doc([span])).status_code == 200
    wait_for(lambda: rt.storage.list_readings(span_id="00000000000000b1"))
    assert rt.pipeline.failed == 1 and calls["n"] >= 2


def _post_pending(client: TestClient, n: int, session: str) -> list[str]:
    spans = [
        otlp_span(f"{0xD000 + i:016x}", llm_attrs(session, text=f"call {i}"), start_s=i)
        for i in range(n)
    ]
    resp = client.post("/ingest/otlp", json=otlp_doc(spans))
    assert resp.status_code == 200
    return resp.json()["span_ids"]


def test_M09_T01_B2_restart_mid_queue_pending_sensed_after_restart(tmp_path: Path) -> None:
    """M09-T01-B2: server restart mid-queue → pending spans sensed after restart (sweeper)."""
    db = tmp_path / "restart.duckdb"
    # First run: no workers, so everything ingested stays queued when the server stops.
    s1 = settings_for(db, workers=0, recovery_window_s=0)
    with TestClient(create_app(s1, decide=down_decide_client(s1))) as client:
        ids = _post_pending(client, 12, "s-restart")
        assert client.app.state.rt.queue.size() == 12
    # Second run with workers; crash recovery off, so only the sweeper can find them.
    s2 = settings_for(db, recovery_window_s=0)
    with TestClient(create_app(s2, decide=down_decide_client(s2))) as client:
        storage = client.app.state.rt.storage
        wait_for(lambda: all(storage.list_readings(span_id=i) for i in ids), timeout=10)
        assert storage.pending_span_ids() == []
        state = client.app.state.rt.engine.session_stats.get("s-restart")
        assert state.steps == 12


def test_M09_T01_B2_stop_waits_for_in_flight_sensing(tmp_path: Path) -> None:
    """M09-T01-B2 (extra): stopping while a worker thread is mid-batch waits for it (storage
    is never closed under a running query) and leaves nothing unaccounted for: every span is
    either sensed or marked pending."""
    db = tmp_path / "stop.duckdb"
    s = settings_for(db, recovery_window_s=0)
    app = create_app(s, decide=down_decide_client(s))
    started = threading.Event()
    with TestClient(app) as client:
        pipeline = client.app.state.rt.pipeline
        real = pipeline.sense_batch

        def slow(ids: list[str]):  # noqa: ANN202
            started.set()
            time.sleep(0.5)
            return real(ids)

        pipeline.sense_batch = slow
        ids = _post_pending(client, 6, "s-stop")
        assert started.wait(5)
    s2 = settings_for(db, workers=0, recovery_window_s=0)
    with TestClient(create_app(s2, decide=down_decide_client(s2))) as client2:
        storage = client2.app.state.rt.storage
        pending = set(storage.pending_span_ids())
        sensed = {i for i in ids if storage.list_readings(span_id=i)}
        assert set(ids) <= pending | sensed
        assert sensed  # the in-flight batch finished and committed


def test_M09_T01_B2_crash_recovery_resenses_unsensed_spans(tmp_path: Path) -> None:
    """M09-T01-B2 (extra): after a crash (queue lost, nothing marked pending), recent spans
    without readings are re-sensed at startup."""
    db = tmp_path / "crash.duckdb"
    s1 = settings_for(db, workers=0)
    app = create_app(s1, decide=down_decide_client(s1))
    client = TestClient(app)
    client.__enter__()
    ids = _post_pending(client, 5, "s-crash")
    rt = client.app.state.rt
    rt.queue._items.clear()  # simulate a crash: the in-memory queue is gone
    rt.queue._known.clear()
    client.__exit__(None, None, None)
    assert rt.storage._con is None
    s2 = settings_for(db)
    with TestClient(create_app(s2, decide=down_decide_client(s2))) as client2:
        storage = client2.app.state.rt.storage
        wait_for(lambda: all(storage.list_readings(span_id=i) for i in ids), timeout=10)


def test_M09_T01_B2_resensing_is_idempotent(client: TestClient) -> None:
    """M09-T01-B2 (extra): a span sensed twice adds no readings or occurrences."""
    route, body = fixture_route(fixture_files()[0].with_name("secret_leak.json"))
    client.post(route, json=body)
    wait_drained(client)
    rt = client.app.state.rt
    before = rt.storage.counts()
    [f] = rt.storage.list_findings(session_id="t-demo")
    for span_id in rt.storage.all_span_ids():
        rt.pipeline.sense(span_id)
    assert rt.storage.counts()["readings"] == before["readings"]
    assert rt.storage.list_findings(session_id="t-demo")[0].occurrences == f.occurrences


def test_M09_T01_worker_count_from_config(tmp_path: Path) -> None:
    """M09-T01 (extra): worker count comes from server.workers; one session → one worker."""
    s = settings_for(tmp_path / "w.duckdb", workers=3)
    with TestClient(create_app(s, decide=down_decide_client(s))) as client:
        rt = client.app.state.rt
        assert len(rt.pipeline._lanes) == 3
        lane = rt.pipeline._lane_for("t-demo")
        assert all(rt.pipeline._lane_for("t-demo") is lane for _ in range(5))
        assert client.get("/api/health").json()["status"] == "ok"


@pytest.mark.slow
def test_M09_T01_G2_200_spans_per_second_for_30s_no_backlog_growth(tmp_path: Path) -> None:
    """M09-T01-G2: worker processes 200 spans/s for 30 s without backlog growth."""
    s = settings_for(tmp_path / "load.duckdb")
    rate, seconds, batch = 200, 30, 20
    with TestClient(create_app(s, decide=down_decide_client(s))) as client:
        rt = client.app.state.rt
        backlog: list[int] = []
        n = 0
        t_start = time.monotonic()
        for sec in range(seconds):
            tick = t_start + sec
            for b in range(rate // batch):
                spans = []
                for _ in range(batch):
                    sess = f"load-{n % 25}"
                    spans.append(
                        otlp_span(
                            f"{0xE0000000 + n:016x}",
                            llm_attrs(sess, text=f"step {n} with some ordinary text"),
                            trace_id=f"{n % 25 + 1:032x}",  # all-zero trace IDs are invalid
                            start_s=n * 0.001,
                        )
                    )
                    n += 1
                assert client.post("/ingest/otlp", json=otlp_doc(spans)).status_code == 200
                delay = tick + (b + 1) * batch / rate - time.monotonic()
                if delay > 0:
                    time.sleep(delay)
            lanes = sum(q.qsize() for q in rt.pipeline._lanes)
            backlog.append(rt.queue.size() + rt.queue.in_flight() + lanes)
        sent_for = time.monotonic() - t_start
        wait_drained(client, timeout=20)
        processed = rt.pipeline.processed
    print(f"\nload: sent {n} spans in {sent_for:.1f}s; backlog per second: {backlog}")
    assert n == rate * seconds and sent_for < seconds * 1.15
    assert processed >= n
    first, last = max(backlog[:5]), max(backlog[-5:])
    assert last <= max(first * 1.5, rate), f"backlog grew: {backlog}"
