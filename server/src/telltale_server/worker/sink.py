"""Storage-backed ``FindingSink`` and ``HistoryProvider`` for the live engine (M04 follow-ups).

The sink buffers what the engine emits for one span (per worker thread) and ``flush``
writes it in one storage transaction. Reading IDs are deterministic, so a span sensed
twice (at-least-once queue, restart recovery) adds nothing: only findings for *new*
readings are upserted, each as one occurrence (storage adds occurrences on merge, M03-D4).
That also makes grouping restart-safe: the engine's in-memory grouper starts empty after a
restart, but storage keeps the counts and the finding ID.
"""

from __future__ import annotations

import statistics
import threading
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from telltale_core.models import Finding, Reading
from telltale_sensors.grouping import GroupedFinding
from telltale_sensors.history import Baseline, Metric
from telltale_server.storage.duckdb_store import DuckDBStorage


@dataclass
class FindingChange:
    kind: Literal["finding.new", "finding.updated"]
    finding: Finding
    endpoint_name: str
    model_version: str | None = None
    fallback: bool = False


@dataclass
class _Pending:
    readings: list[Reading] = field(default_factory=list)
    findings: list[tuple[Finding, str, str | None]] = field(default_factory=list)


class StorageFindingSink:
    """``telltale_sensors.sinks.FindingSink`` over ``DuckDBStorage``, flushed per batch of
    spans (one transaction)."""

    def __init__(self, storage: DuckDBStorage) -> None:
        self.storage = storage
        self._local = threading.local()

    def _pending(self) -> _Pending:
        p = getattr(self._local, "pending", None)
        if p is None:
            p = self._local.pending = _Pending()
        return p

    # --- FindingSink protocol (called by Engine.process) --------------------------------

    def write_readings(self, readings: Sequence[Reading]) -> None:
        self._pending().readings.extend(readings)

    def upsert_finding(self, grouped: GroupedFinding) -> None:
        f = grouped.finding  # the engine mutates this object later: snapshot it now
        self._pending().findings.append(
            (f.model_copy(deep=True), grouped.endpoint_name, f.last_reading)
        )

    # --- worker side ---------------------------------------------------------------------

    def discard(self) -> None:
        self._local.pending = _Pending()

    def flush(self) -> list[FindingChange]:
        """Write this thread's buffered readings and findings in one transaction."""
        pending = self._pending()
        self._local.pending = _Pending()
        if not pending.readings and not pending.findings:
            return []
        changes: list[FindingChange] = []
        by_id = {r.reading_id: r for r in pending.readings if r.reading_id}
        with self.storage.transaction() as con:
            known: set[str] = set()
            if by_id:
                ids = list(by_id)
                marks = ", ".join("?" for _ in ids)
                rows = con.execute(
                    f"SELECT reading_id FROM readings WHERE reading_id IN ({marks})", ids
                ).fetchall()
                known = {r[0] for r in rows}
            _insert_readings(con, [r for r in pending.readings if r.reading_id not in known])
            for finding, name, reading_id in pending.findings:
                if reading_id is None or reading_id in known or reading_id not in by_id:
                    continue  # already counted (re-sensed span)
                exists = con.execute(
                    "SELECT 1 FROM findings WHERE session_id = ? AND group_key = ?",
                    [finding.session_id, finding.group_key],
                ).fetchone()
                stored = self.storage.upsert_finding(
                    finding.model_copy(update={"occurrences": 1, "last_reading": reading_id})
                )
                source = by_id[reading_id]
                changes.append(
                    FindingChange(
                        "finding.updated" if exists else "finding.new",
                        stored,
                        name,
                        source.model_version,
                        source.fallback,
                    )
                )
        return changes


_READING_COLS = (
    "reading_id, span_id, session_id, endpoint_id, sensor, sensor_version, label, value, "
    "severity, confidence, evidence_field, evidence_start, evidence_end, evidence_excerpt, "
    "linked_span_id, model_version, fallback, created_at"
)
_ROW_MARKS = "(" + ", ".join("?" for _ in _READING_COLS.split(",")) + ")"
_INSERT_CHUNK = 200


def _insert_readings(con: Any, readings: Sequence[Reading]) -> None:
    """Insert readings with multi-row statements (one DuckDB statement per chunk; per-row
    ``DuckDBStorage.insert_reading`` costs ~1 ms each). Same columns and defaults as
    ``insert_reading``; batch insert requested from M03."""
    rows: list[list[Any]] = []
    for r in readings:
        if not (r.span_id and r.session_id and r.sensor):
            raise ValueError("reading needs span_id, session_id and sensor before storage")
        ev = r.evidence
        rows.append(
            [
                r.reading_id or f"rd_{uuid.uuid4().hex[:12]}",
                r.span_id,
                r.session_id,
                r.endpoint_id,
                r.sensor,
                r.sensor_version or "0",
                r.label,
                r.value,
                r.severity.value,
                r.confidence,
                ev.field if ev else None,
                ev.start if ev else None,
                ev.end if ev else None,
                ev.excerpt if ev else None,
                r.linked_span_id,
                r.model_version,
                r.fallback,
                r.created_at or datetime.now(UTC),
            ]
        )
    for i in range(0, len(rows), _INSERT_CHUNK):
        chunk = rows[i : i + _INSERT_CHUNK]
        values = ", ".join(_ROW_MARKS for _ in chunk)
        con.execute(
            f"INSERT INTO readings ({_READING_COLS}) VALUES {values} "
            "ON CONFLICT (reading_id) DO NOTHING",
            [v for row in chunk for v in row],
        )


class StorageHistory:
    """``HistoryProvider`` over stored sessions: per-agent medians of tokens / calls.

    The session being sensed is excluded (set per worker thread with ``exclude``). Values
    are cached for ``ttl_s`` so a busy session doesn't query storage per span. The cache is
    dropped when the pipeline starts sensing a session it hasn't seen yet (``exclude`` runs on
    the pipeline thread, before the sensors): sessions are stored at ingest, before sensing,
    so when many sessions arrive in one burst (M13: a sandbox run's spans forwarded in one
    export) a later session still sees the earlier ones as history.
    """

    SEEN_MAX = 10_000

    def __init__(self, storage: DuckDBStorage, *, ttl_s: float = 30.0, limit: int = 200) -> None:
        self.storage = storage
        self.ttl_s = ttl_s
        self.limit = limit
        self._cache: dict[tuple[str, str], tuple[float, list[tuple[str, float]]]] = {}
        self._seen: set[str] = set()
        self._lock = threading.Lock()
        self._local = threading.local()

    def exclude(self, session_id: str | None) -> None:
        self._local.exclude = session_id
        if session_id is None:
            return
        with self._lock:
            if session_id not in self._seen:
                if len(self._seen) >= self.SEEN_MAX:
                    self._seen.clear()
                self._seen.add(session_id)
                self._cache.clear()  # a new session was stored since the cache was filled

    def _values(self, agent: str, metric: Metric) -> list[tuple[str, float]]:
        key = (agent, metric)
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(key)
            if hit and now - hit[0] < self.ttl_s:
                return hit[1]
        expr = "input_tokens + output_tokens + cache_tokens" if metric == "tokens" else "calls"
        rows = self.storage.query(
            f"SELECT session_id, {expr} AS v FROM sessions WHERE agent = ? "
            "AND ended_at IS NOT NULL ORDER BY started_at DESC LIMIT ?",
            [agent, self.limit],
        )
        values = [(r["session_id"], float(r["v"] or 0)) for r in rows]
        with self._lock:
            self._cache[key] = (now, values)
        return values

    def baseline(self, agent: str, metric: Metric) -> Baseline | None:
        skip = getattr(self._local, "exclude", None)
        vals = [v for sid, v in self._values(agent, metric) if sid != skip]
        if not vals:
            return None
        return Baseline(median=float(statistics.median(vals)), sessions=len(vals))
