"""M13 (found running the demo on the Docker runtime): a sandbox run's spans arrive in one
burst at the end, so the token counter's history (M09 ``StorageHistory``, cached per agent for
``ttl_s``) was filled before the burst's sessions were stored and still stale when the spiking
session was sensed: no ``token_spike``. The pipeline calls ``exclude(session)`` on its own
thread before the sensors run (the sensors run on the engine's executor threads); a session
not seen before now drops the cache."""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from telltale_core.models import SessionRecord
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.worker.sink import StorageHistory

T0 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)


def _session(st: DuckDBStorage, sid: str, i: int, agent: str = "sdlc") -> None:
    st.upsert_session(
        SessionRecord(
            session_id=sid,
            source="test",
            repo_id="r",
            agent=agent,
            started_at=T0 + timedelta(seconds=i),
            ended_at=T0 + timedelta(seconds=i, milliseconds=500),
            calls=3,
        )
    )


def _on_sensor_thread(history: StorageHistory, agent: str) -> Any:
    """``baseline`` as the engine calls it: from another thread than the pipeline's."""
    out: list[Any] = []
    t = threading.Thread(target=lambda: out.append(history.baseline(agent, "calls")))
    t.start()
    t.join()
    return out[0]


def test_M13_history_new_session_in_a_burst_sees_the_earlier_ones(tmp_path: Path) -> None:
    with DuckDBStorage(tmp_path / "h.duckdb") as st:
        history = StorageHistory(st, ttl_s=3600)
        assert _on_sensor_thread(history, "sdlc") is None  # empty history, cached
        for i in range(1, 6):
            _session(st, f"base-{i}", i)
        _session(st, "spike", 9)
        # the pipeline starts sensing the burst's sessions (all stored at ingest)
        for sid in ("base-1", "base-2", "spike"):
            history.exclude(sid)
        b = _on_sensor_thread(history, "sdlc")
        assert b is not None and b.sessions >= 5


def test_M13_history_cache_kept_for_known_sessions(tmp_path: Path, monkeypatch) -> None:
    """Spans of sessions already seen reuse the cache (no query per span)."""
    with DuckDBStorage(tmp_path / "h.duckdb") as st:
        history = StorageHistory(st, ttl_s=3600)
        _session(st, "a1", 1)
        calls = {"n": 0}
        real = st.query

        def counting(*a: Any, **k: Any) -> Any:
            calls["n"] += 1
            return real(*a, **k)

        monkeypatch.setattr(st, "query", counting)
        for _ in range(5):
            history.exclude("a1")
            assert _on_sensor_thread(history, "sdlc").sessions == 1
        assert calls["n"] == 1
        history.exclude("a2")  # a new session: one refresh
        _on_sensor_thread(history, "sdlc")
        assert calls["n"] == 2
