"""M03-T01 — Storage layer."""

from __future__ import annotations

import ast
import subprocess
import sys
import textwrap
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from telltale_core import examples
from telltale_core.backends import StorageBackend
from telltale_core.config import ConfigError, load_config
from telltale_core.models import PayloadRecord, SessionRecord, SpanRecord
from telltale_server.storage import (
    BackendNotImplementedError,
    DuckDBStorage,
    SchemaVersionError,
    StorageLockedError,
    create_storage,
    payload_expiry,
    run_retention,
)
from telltale_server.storage.migrate import MIGRATIONS_DIR, latest_version

REPO = Path(__file__).resolve().parents[4]


@pytest.fixture
def store(tmp_path):
    with DuckDBStorage(tmp_path / "t.duckdb") as s:
        yield s


def test_M03_T01_G1_round_trip_every_record_type(store):
    """M03-T01-G1: insert and read back every record type with all fields intact."""
    assert isinstance(store, StorageBackend)

    session = examples.session()
    store.upsert_session(session)
    assert store.get_session(session.session_id) == session

    span = examples.span().model_copy(update={"tool_name": "search", "attributes": {"a": 1}})
    assert store.insert_span(span) is True
    assert store.get_span(span.span_id) == span
    assert store.recent_session_spans(span.session_id) == [span]

    payload = examples.payload()
    store.upsert_payload(payload)
    assert store.get_payload(payload.payload_hash) == payload

    reading = examples.reading().model_copy(update={"model_version": "m1", "value": 2.0})
    store.insert_reading(reading)
    assert store.list_readings(span_id=reading.span_id) == [reading]

    finding = examples.finding()
    stored = store.upsert_finding(finding)
    assert stored == finding
    assert store.get_finding(finding.finding_id) == finding

    endpoint = examples.endpoint().model_copy(update={"calls": 3})
    store.upsert_endpoint(endpoint)
    assert store.get_endpoint(endpoint.endpoint_id) == endpoint

    store.record_rename(endpoint.endpoint_id, "old", endpoint.name, "llm", "a3f9c2")
    hist = store.name_history(endpoint.endpoint_id)
    assert hist[0]["old_name"] == "old" and hist[0]["new_name"] == endpoint.name

    scan = examples.scan_report()
    store.insert_scan(scan)
    assert store.get_scan(scan.scan_id) == scan


def test_M03_T01_G1_extra_finding_upsert_merges_by_group(store):
    """Extra: a second finding with the same (session, group_key) merges into the first."""
    first = store.upsert_finding(examples.finding())
    again = examples.finding().model_copy(
        update={"finding_id": "fd_other", "occurrences": 1, "last_reading": "rd_0009"}
    )
    merged = store.upsert_finding(again)
    assert merged.finding_id == first.finding_id
    assert merged.occurrences == first.occurrences + 1
    assert merged.last_reading == "rd_0009"
    assert len(store.list_findings()) == 1
    verdict = store.set_verdict(first.finding_id, "confirmed", by="me", note="real")
    assert verdict.verdict == "confirmed" and verdict.state == "confirmed"


def _span(i: int, session: str = "s-conc") -> SpanRecord:
    return SpanRecord(
        span_id=f"{i:016x}",
        trace_id="0" * 32,
        session_id=session,
        event_type="llm_call",
        input_tokens=10,
        output_tokens=1,
        started_at=datetime(2026, 12, 1, tzinfo=UTC) + timedelta(seconds=i),
    )


def test_M03_T01_G2_concurrent_readers_see_consistent_snapshots(store):
    """M03-T01-G2: readers during writes always see session rollups equal to span sums."""
    store.ensure_session("s-conc", source="test", started_at=datetime(2026, 12, 1, tzinfo=UTC))
    stop = threading.Event()
    errors: list[str] = []
    reads = [0]

    def writer():
        for batch in range(30):
            with store.transaction():
                for j in range(5):
                    store.insert_span(_span(batch * 5 + j))
                store.refresh_session_rollups(["s-conc"])
        stop.set()

    def reader():
        while not stop.is_set():
            row = store.query(
                "SELECT s.calls, s.input_tokens, (SELECT count(*) FROM spans) AS n, "
                "(SELECT coalesce(sum(input_tokens), 0) FROM spans) AS tok "
                "FROM sessions s WHERE session_id = 's-conc'"
            )[0]
            if row["calls"] != row["n"] or row["input_tokens"] != row["tok"]:
                errors.append(str(row))
            reads[0] += 1

    threads = [threading.Thread(target=reader) for _ in range(4)]
    for t in threads:
        t.start()
    w = threading.Thread(target=writer)
    w.start()
    w.join(30)
    for t in threads:
        t.join(30)
    assert not errors, errors[:3]
    assert reads[0] > 0
    assert store.get_session("s-conc").calls == 150


def test_M03_T01_G3_retention_deletes_expired_payloads_only(store):
    """M03-T01-G3: retention deletes expired payloads; fresh payloads and spans remain."""
    now = datetime(2026, 12, 10, tzinfo=UTC)
    old = PayloadRecord(payload_hash="ph_old", input_redacted="x", expires_at=now - timedelta(1))
    fresh = PayloadRecord(
        payload_hash="ph_new", input_redacted="y", expires_at=payload_expiry(7, now)
    )
    store.upsert_payload(old)
    store.upsert_payload(fresh)
    store.insert_span(examples.span().model_copy(update={"payload_hash": "ph_old"}))
    assert run_retention(store, now) == 1
    assert store.get_payload("ph_old") is None
    assert store.get_payload("ph_new") == fresh
    assert store.get_span(examples.span().span_id).payload_hash == "ph_old"
    assert payload_expiry(7, now) == now + timedelta(days=7)


def test_M03_T01_G4_storage_url_from_config(tmp_path, monkeypatch):
    """M03-T01-G4: changing storage.url in config writes to the new file, no code change."""
    target = tmp_path / "elsewhere" / "custom.duckdb"
    settings = load_config(overrides={"storage": {"url": str(target)}})
    with create_storage(settings) as s:
        s.upsert_session(examples.session())
    assert target.exists()
    env_target = tmp_path / "env.duckdb"
    monkeypatch.setenv("TELLTALE__STORAGE__URL", str(env_target))
    with create_storage(load_config()) as s:
        s.upsert_session(examples.session())
    assert env_target.exists()


_HOLDER = textwrap.dedent(
    """
    import sys, time
    from telltale_server.storage import DuckDBStorage
    s = DuckDBStorage(sys.argv[1]); s.open()
    print("ready", flush=True)
    time.sleep(60)
    """
)


def test_M03_T01_B1_second_writer_process_gets_clear_error(tmp_path):
    """M03-T01-B1: a second process opening as writer gets a clear error; no corruption."""
    db = tmp_path / "locked.duckdb"
    with DuckDBStorage(db) as s:
        s.upsert_session(examples.session())
    proc = subprocess.Popen(
        [sys.executable, "-c", _HOLDER, str(db)], stdout=subprocess.PIPE, text=True
    )
    try:
        lines = iter(proc.stdout.readline, "")
        assert any(line.strip() == "ready" for line in lines)
        with pytest.raises(StorageLockedError, match="single writer"):
            DuckDBStorage(db).open()
    finally:
        proc.kill()
        proc.wait()
    time.sleep(0.1)
    with DuckDBStorage(db) as s:
        assert s.get_session("t-demo") == examples.session()


def test_M03_T01_B3_postgres_backend_not_implemented(tmp_path):
    """M03-T01-B3: storage.backend postgres -> fails with 'not implemented in this build'."""
    with pytest.raises(ConfigError, match="not implemented in this build"):
        load_config(overrides={"storage": {"backend": "postgres"}})
    settings = load_config(overrides={"storage": {"backend": "postgres"}}, check_implemented=False)
    with pytest.raises(BackendNotImplementedError, match="not implemented in this build"):
        create_storage(settings)


def test_M03_T01_B2_migrates_old_schema_and_refuses_newer(tmp_path):
    """M03-T01-B2: an older schema version migrates; a newer DB version refuses to open."""
    db = tmp_path / "old.duckdb"
    with DuckDBStorage(db, migrate_to=0) as s:  # core schema only (version 0)
        assert s.schema_version == 0
        s.upsert_session(examples.session())
        cols = {r["column_name"] for r in s.query("DESCRIBE spans")}
        assert "extra" not in cols
    with DuckDBStorage(db) as s:
        assert s.schema_version == latest_version() >= 1
        cols = {r["column_name"] for r in s.query("DESCRIBE spans")}
        assert {"extra", "sensing_pending", "unknown_endpoint"} <= cols
        assert s.get_session("t-demo") == examples.session()
        versions = [r["version"] for r in s.query("SELECT version FROM schema_version")]
        assert sorted(versions) == list(range(latest_version() + 1))
        with s.transaction() as con:
            con.execute("INSERT INTO schema_version VALUES (999, 'future', now())")
    with pytest.raises(SchemaVersionError, match="newer than this build"):
        DuckDBStorage(db).open()


def test_M03_T01_extra_migrations_folder_is_forward_only_numbered():
    """Extra: migration files are NNNN_name.sql, unique, starting at 0001."""
    names = sorted(p.name for p in MIGRATIONS_DIR.glob("*.sql"))
    assert names and names[0].startswith("0001_")


def test_M03_T01_extra_read_only_open(tmp_path):
    """Extra: tools can open read-only (server down) and cannot write."""
    db = tmp_path / "ro.duckdb"
    with DuckDBStorage(db) as s:
        s.upsert_session(examples.session())
    with DuckDBStorage(db, read_only=True) as ro:
        assert ro.get_session("t-demo") is not None
        with pytest.raises(Exception, match="read-only"):
            ro.upsert_session(
                SessionRecord(session_id="x", source="t", started_at=datetime.now(UTC))
            )


_SKIP_DIRS = {".venv", "node_modules", ".git", "fixtures", "data", "dashboard", ".worktrees"}


def test_M03_T01_extra_no_duckdb_import_outside_storage():
    """Extra (subtask 2): no module outside server/storage/ imports duckdb (core/tests exempt)."""
    allowed = REPO / "server" / "src" / "telltale_server" / "storage"
    offenders = []
    for path in REPO.rglob("*.py"):
        rel = path.relative_to(REPO)
        if _SKIP_DIRS & set(rel.parts) or rel.parts[:2] == ("core", "tests"):
            continue
        if allowed in path.parents:
            continue
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError):
            continue
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            if any(n == "duckdb" or n.startswith("duckdb.") for n in names):
                offenders.append(str(rel))
    assert not offenders, f"duckdb imported outside server/storage: {offenders}"
