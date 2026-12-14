"""DuckDB implementation of ``telltale_core.backends.StorageBackend``.

Concurrency model (DECISIONS.md M03-Q3): the server process owns the database file. One
read-write connection is shared and every write runs under a process-wide lock (single
writer); reads use a per-thread cursor on the same database, so they see a consistent,
committed snapshot while a write is in progress. A second process that tries to open the
same file for writing gets ``StorageLockedError``; tools can open with ``read_only=True``
while the server is down.

This is the only package allowed to import ``duckdb`` (enforced by an import test).
"""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import duckdb
import structlog

from telltale_core.models import (
    EndpointRecord,
    Finding,
    FindingText,
    PayloadRecord,
    Reading,
    ScanReport,
    SessionRecord,
    Severity,
    SpanRecord,
)
from telltale_server.storage.errors import StorageError, StorageLockedError
from telltale_server.storage.migrate import current_version, migrate

log = structlog.get_logger(__name__)

SPAN_COLUMNS = (
    "span_id",
    "trace_id",
    "parent_span_id",
    "session_id",
    "endpoint_id",
    "event_type",
    "name",
    "provider",
    "model",
    "tool_name",
    "capture_layer",
    "input_tokens",
    "output_tokens",
    "cache_read",
    "cache_write",
    "latency_ms",
    "status",
    "loop_step",
    "commit_sha",
    "payload_hash",
    "started_at",
)
SESSION_COLUMNS = tuple(SessionRecord.model_fields)
PAYLOAD_COLUMNS = tuple(PayloadRecord.model_fields)
ENDPOINT_COLUMNS = tuple(EndpointRecord.model_fields)
FINDING_COLUMNS = (
    "finding_id",
    "sensor",
    "label",
    "group_key",
    "session_id",
    "endpoint_id",
    "severity",
    "confidence",
    "state",
    "occurrences",
    "first_reading",
    "last_reading",
    "text_json",
    "step",
    "linked_span_id",
    "verdict",
    "verdict_by",
    "verdict_at",
    "verdict_note",
    "created_at",
    "updated_at",
)
_SEVERITY_ORDER = {s.value: s.rank for s in Severity}


def _now() -> datetime:
    return datetime.now(UTC)


def _dump(value: Any) -> str | None:
    return None if value is None else json.dumps(value, sort_keys=True, default=str)


def _load(value: Any) -> Any:
    if value is None or not isinstance(value, str):
        return value
    return json.loads(value)


def _new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


class DuckDBStorage:
    """Single-writer DuckDB store. Use as a context manager or call ``open()``/``close()``."""

    def __init__(self, url: str | Path, *, read_only: bool = False, migrate_to: int | None = None):
        self.url = str(url)
        self.read_only = read_only
        self._migrate_to = migrate_to
        self._con: duckdb.DuckDBPyConnection | None = None
        self._wlock = threading.RLock()
        self._local = threading.local()
        self._tx_owner: int | None = None
        self._tx_depth = 0
        self.schema_version: int | None = None

    # --- lifecycle ------------------------------------------------------------------------

    def open(self) -> None:
        if self._con is not None:
            return
        if self.url != ":memory:" and not self.read_only:
            Path(self.url).parent.mkdir(parents=True, exist_ok=True)
        try:
            con = duckdb.connect(self.url, read_only=self.read_only)
        except duckdb.IOException as exc:
            msg = str(exc)
            if "lock" in msg.lower():
                raise StorageLockedError(
                    f"storage file {self.url} is already open for writing by another process "
                    "(DuckDB allows a single writer: the Telltale server owns it). Stop the "
                    "other process, use the server API, or open read-only."
                ) from None
            raise StorageError(f"cannot open storage file {self.url}: {msg}") from None
        try:
            con.execute("SET GLOBAL TimeZone = 'UTC'")
            if self.read_only:
                self.schema_version = current_version(con)
            else:
                _, self.schema_version = migrate(con, target=self._migrate_to)
        except Exception:
            con.close()
            raise
        self._con = con
        log.info("storage.open", url=self.url, read_only=self.read_only, schema=self.schema_version)

    def close(self) -> None:
        with self._wlock:
            if self._con is not None:
                self._con.close()
                self._con = None
            self._local = threading.local()

    def __enter__(self) -> DuckDBStorage:
        self.open()
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    @property
    def con(self) -> duckdb.DuckDBPyConnection:
        if self._con is None:
            raise StorageError("storage is not open")
        return self._con

    # --- connections and transactions -----------------------------------------------------

    def _in_tx(self) -> bool:
        return self._tx_owner == threading.get_ident()

    def _reader(self) -> duckdb.DuckDBPyConnection:
        """Connection for reads: the write connection inside this thread's transaction,
        otherwise a per-thread cursor (committed snapshot)."""
        if self._in_tx():
            return self.con
        cur = getattr(self._local, "cursor", None)
        if cur is None or getattr(self._local, "owner", None) is not self._con:
            cur = self.con.cursor()
            self._local.cursor = cur
            self._local.owner = self._con
        return cur

    @contextmanager
    def transaction(self) -> Iterator[duckdb.DuckDBPyConnection]:
        """Serialised write transaction; nested calls join the outer one."""
        if self.read_only:
            raise StorageError("storage was opened read-only")
        with self._wlock:
            if self._tx_depth:
                self._tx_depth += 1
                try:
                    yield self.con
                finally:
                    self._tx_depth -= 1
                return
            con = self.con
            con.execute("BEGIN TRANSACTION")
            self._tx_owner = threading.get_ident()
            self._tx_depth = 1
            try:
                yield con
                con.execute("COMMIT")
            except BaseException:
                con.execute("ROLLBACK")
                raise
            finally:
                self._tx_depth = 0
                self._tx_owner = None

    def query(self, sql: str, params: Sequence[Any] | None = None) -> list[dict[str, Any]]:
        """Read-only SQL helper for API code (M09): returns rows as dicts."""
        cur = self._reader().execute(sql, list(params or []))
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, row, strict=True)) for row in cur.fetchall()]

    def _one(self, sql: str, params: Sequence[Any]) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def counts(self) -> dict[str, int]:
        tables = (
            "sessions",
            "spans",
            "payloads",
            "endpoints",
            "readings",
            "findings",
            "scans",
            "unfitted_events",
            "proxy_matches",
        )
        return {t: int(self.query(f"SELECT count(*) AS n FROM {t}")[0]["n"]) for t in tables}

    # --- sessions -------------------------------------------------------------------------

    def upsert_session(self, session: SessionRecord) -> None:
        data = session.model_dump()
        cols = ", ".join(SESSION_COLUMNS)
        marks = ", ".join("?" for _ in SESSION_COLUMNS)
        updates = ", ".join(f"{c} = excluded.{c}" for c in SESSION_COLUMNS if c != "session_id")
        with self.transaction() as con:
            con.execute(
                f"INSERT INTO sessions ({cols}) VALUES ({marks}) "
                f"ON CONFLICT (session_id) DO UPDATE SET {updates}",
                [data[c] for c in SESSION_COLUMNS],
            )

    def ensure_session(
        self,
        session_id: str,
        *,
        source: str,
        started_at: datetime,
        ended_at: datetime | None = None,
        repo_id: str | None = None,
        agent: str | None = None,
    ) -> None:
        """Create the session or widen its time range; fill repo/agent if still empty."""
        with self.transaction() as con:
            con.execute(
                "INSERT INTO sessions (session_id, source, repo_id, agent, started_at, ended_at) "
                "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (session_id) DO UPDATE SET "
                "started_at = least(sessions.started_at, excluded.started_at), "
                "ended_at = CASE WHEN sessions.ended_at IS NULL THEN excluded.ended_at "
                "  WHEN excluded.ended_at IS NULL THEN sessions.ended_at "
                "  ELSE greatest(sessions.ended_at, excluded.ended_at) END, "
                "repo_id = coalesce(sessions.repo_id, excluded.repo_id), "
                "agent = coalesce(sessions.agent, excluded.agent)",
                [session_id, source, repo_id, agent, started_at, ended_at],
            )

    def set_session_reported_cost(self, session_id: str, cost_usd: float) -> None:
        with self.transaction() as con:
            con.execute(
                "UPDATE sessions SET reported_cost_usd = ? WHERE session_id = ?",
                [cost_usd, session_id],
            )

    def refresh_session_rollups(self, session_ids: Iterable[str]) -> None:
        """Recompute calls, tokens and cost from spans.

        Counted spans: every span except agent/handoff spans and proxy (L0) spans that matched
        an SDK span (those are the same call seen twice). Cost: the agent-reported cost when
        present (Claude Code), else the sum of span costs (null if no span has a cost).
        """
        ids = sorted(set(session_ids))
        if not ids:
            return
        marks = ", ".join("?" for _ in ids)
        with self.transaction() as con:
            con.execute(
                f"""
                UPDATE sessions SET
                    calls = coalesce(r.calls, 0),
                    input_tokens = coalesce(r.input_tokens, 0),
                    output_tokens = coalesce(r.output_tokens, 0),
                    cache_tokens = coalesce(r.cache_tokens, 0),
                    cost_usd = coalesce(sessions.reported_cost_usd, r.cost_usd)
                FROM (
                    SELECT s.session_id,
                           count(sp.span_id) AS calls,
                           sum(sp.input_tokens) AS input_tokens,
                           sum(sp.output_tokens) AS output_tokens,
                           sum(coalesce(sp.cache_read, 0) + coalesce(sp.cache_write, 0))
                               AS cache_tokens,
                           sum(sp.cost_usd) AS cost_usd
                    FROM sessions s
                    LEFT JOIN spans sp ON sp.session_id = s.session_id
                        AND sp.event_type <> 'handoff'
                        AND NOT EXISTS (
                            SELECT 1 FROM proxy_matches pm
                            WHERE pm.proxy_span_id = sp.span_id AND pm.sdk_span_id IS NOT NULL)
                    WHERE s.session_id IN ({marks})
                    GROUP BY s.session_id
                ) r
                WHERE sessions.session_id = r.session_id
                """,
                ids,
            )

    def get_session(self, session_id: str) -> SessionRecord | None:
        row = self._one("SELECT * FROM sessions WHERE session_id = ?", [session_id])
        return None if row is None else SessionRecord(**{c: row[c] for c in SESSION_COLUMNS})

    def list_sessions(self, limit: int = 100) -> list[SessionRecord]:
        rows = self.query("SELECT * FROM sessions ORDER BY started_at DESC LIMIT ?", [limit])
        return [SessionRecord(**{c: r[c] for c in SESSION_COLUMNS}) for r in rows]

    # --- spans ----------------------------------------------------------------------------

    def insert_span(
        self,
        span: SpanRecord,
        *,
        extra: Mapping[str, Any] | None = None,
        repo_id: str | None = None,
        cost_usd: float | None = None,
        ended_at: datetime | None = None,
        unknown_endpoint: bool = False,
        sensing_pending: bool = False,
    ) -> bool:
        """Insert a span; False if the span ID already exists (idempotent ingest)."""
        data = span.model_dump()
        values = [data[c] for c in SPAN_COLUMNS]
        values = [v.value if hasattr(v, "value") else v for v in values]
        cols = (
            *SPAN_COLUMNS,
            "attributes",
            "extra",
            "repo_id",
            "cost_usd",
            "ended_at",
            "unknown_endpoint",
            "sensing_pending",
            "ingested_at",
        )
        values += [
            _dump(data["attributes"]),
            _dump(dict(extra) if extra else {}),
            repo_id,
            cost_usd,
            ended_at,
            unknown_endpoint,
            sensing_pending,
            _now(),
        ]
        marks = ", ".join("?" for _ in cols)
        with self.transaction() as con:
            exists = con.execute("SELECT 1 FROM spans WHERE span_id = ?", [span.span_id]).fetchone()
            if exists:
                return False
            con.execute(f"INSERT INTO spans ({', '.join(cols)}) VALUES ({marks})", values)
        return True

    @staticmethod
    def _span_from_row(row: Mapping[str, Any]) -> SpanRecord:
        data = {c: row[c] for c in SPAN_COLUMNS}
        data["attributes"] = _load(row.get("attributes")) or {}
        return SpanRecord(**data)

    def get_span(self, span_id: str) -> SpanRecord | None:
        row = self._one("SELECT * FROM spans WHERE span_id = ?", [span_id])
        return None if row is None else self._span_from_row(row)

    def get_span_row(self, span_id: str) -> dict[str, Any] | None:
        """Every stored column of a span (incl. extra, cost, flags), JSON decoded."""
        row = self._one("SELECT * FROM spans WHERE span_id = ?", [span_id])
        if row is not None:
            row["attributes"] = _load(row["attributes"]) or {}
            row["extra"] = _load(row["extra"]) or {}
        return row

    def existing_span_ids(self, span_ids: Iterable[str]) -> set[str]:
        ids = list(set(span_ids))
        if not ids:
            return set()
        marks = ", ".join("?" for _ in ids)
        rows = self.query(f"SELECT span_id FROM spans WHERE span_id IN ({marks})", ids)
        return {r["span_id"] for r in rows}

    def recent_session_spans(self, session_id: str, limit: int = 50) -> Sequence[SpanRecord]:
        """The session's latest ``limit`` spans, oldest first."""
        rows = self.query(
            "SELECT * FROM (SELECT * FROM spans WHERE session_id = ? "
            "ORDER BY started_at DESC, span_id DESC LIMIT ?) ORDER BY started_at, span_id",
            [session_id, limit],
        )
        return [self._span_from_row(r) for r in rows]

    def session_spans(self, session_id: str) -> list[SpanRecord]:
        rows = self.query(
            "SELECT * FROM spans WHERE session_id = ? ORDER BY started_at, ingested_at, span_id",
            [session_id],
        )
        return [self._span_from_row(r) for r in rows]

    def all_span_ids(self) -> list[str]:
        return [r["span_id"] for r in self.query("SELECT span_id FROM spans ORDER BY span_id")]

    def mark_sensing_pending(self, span_ids: Iterable[str], pending: bool = True) -> None:
        ids = list(span_ids)
        if not ids:
            return
        marks = ", ".join("?" for _ in ids)
        with self.transaction() as con:
            con.execute(
                f"UPDATE spans SET sensing_pending = ? WHERE span_id IN ({marks})", [pending, *ids]
            )

    def pending_span_ids(self, limit: int = 1000) -> list[str]:
        rows = self.query(
            "SELECT span_id FROM spans WHERE sensing_pending ORDER BY ingested_at, span_id LIMIT ?",
            [limit],
        )
        return [r["span_id"] for r in rows]

    def spans_for_matching(
        self, session_ids: Iterable[str], trace_ids: Iterable[str]
    ) -> list[dict[str, Any]]:
        """LLM-call spans in the given sessions or traces (proxy and SDK), for matching."""
        sids, tids = list(set(session_ids)), list(set(trace_ids))
        if not sids and not tids:
            return []
        conds, params = [], []
        if sids:
            conds.append(f"session_id IN ({', '.join('?' for _ in sids)})")
            params += sids
        if tids:
            conds.append(f"trace_id IN ({', '.join('?' for _ in tids)})")
            params += tids
        return self.query(
            "SELECT span_id, trace_id, session_id, model, capture_layer, started_at, repo_id "
            f"FROM spans WHERE event_type = 'llm_call' AND ({' OR '.join(conds)}) "
            "ORDER BY started_at, span_id",
            params,
        )

    # --- payloads -------------------------------------------------------------------------

    def upsert_payload(self, payload: PayloadRecord) -> None:
        """Content-addressed: re-seeing a payload only extends its expiry."""
        data = payload.model_dump()
        cols = ", ".join(PAYLOAD_COLUMNS)
        marks = ", ".join("?" for _ in PAYLOAD_COLUMNS)
        with self.transaction() as con:
            con.execute(
                f"INSERT INTO payloads ({cols}) VALUES ({marks}) ON CONFLICT (payload_hash) "
                "DO UPDATE SET expires_at = CASE WHEN payloads.expires_at IS NULL "
                "OR excluded.expires_at IS NULL THEN NULL "
                "ELSE greatest(payloads.expires_at, excluded.expires_at) END",
                [data[c] for c in PAYLOAD_COLUMNS],
            )

    def get_payload(self, payload_hash: str) -> PayloadRecord | None:
        row = self._one("SELECT * FROM payloads WHERE payload_hash = ?", [payload_hash])
        return None if row is None else PayloadRecord(**{c: row[c] for c in PAYLOAD_COLUMNS})

    def delete_expired_payloads(self, now: datetime | None = None) -> int:
        """Delete payloads whose ``expires_at`` has passed. Spans keep their payload_hash."""
        now = now or _now()
        with self.transaction() as con:
            n = con.execute(
                "SELECT count(*) FROM payloads WHERE expires_at IS NOT NULL AND expires_at < ?",
                [now],
            ).fetchone()[0]
            con.execute(
                "DELETE FROM payloads WHERE expires_at IS NOT NULL AND expires_at < ?", [now]
            )
        return int(n)

    # --- readings and findings ------------------------------------------------------------

    def insert_reading(self, reading: Reading) -> None:
        if not (reading.span_id and reading.session_id and reading.sensor):
            raise ValueError("reading needs span_id, session_id and sensor before storage")
        ev = reading.evidence
        with self.transaction() as con:
            con.execute(
                "INSERT INTO readings (reading_id, span_id, session_id, endpoint_id, sensor, "
                "sensor_version, label, value, severity, confidence, evidence_field, "
                "evidence_start, evidence_end, evidence_excerpt, linked_span_id, model_version, "
                "fallback, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, "
                "?, ?) ON CONFLICT (reading_id) DO NOTHING",
                [
                    reading.reading_id or _new_id("rd"),
                    reading.span_id,
                    reading.session_id,
                    reading.endpoint_id,
                    reading.sensor,
                    reading.sensor_version or "0",
                    reading.label,
                    reading.value,
                    reading.severity.value,
                    reading.confidence,
                    ev.field if ev else None,
                    ev.start if ev else None,
                    ev.end if ev else None,
                    ev.excerpt if ev else None,
                    reading.linked_span_id,
                    reading.model_version,
                    reading.fallback,
                    reading.created_at or _now(),
                ],
            )

    def list_readings(
        self, *, span_id: str | None = None, session_id: str | None = None
    ) -> list[Reading]:
        conds, params = [], []
        if span_id:
            conds.append("span_id = ?")
            params.append(span_id)
        if session_id:
            conds.append("session_id = ?")
            params.append(session_id)
        where = f"WHERE {' AND '.join(conds)}" if conds else ""
        rows = self.query(f"SELECT * FROM readings {where} ORDER BY created_at, reading_id", params)
        out = []
        for r in rows:
            evidence = None
            if r["evidence_field"] is not None:
                evidence = {
                    "field": r["evidence_field"],
                    "start": r["evidence_start"],
                    "end": r["evidence_end"],
                    "excerpt": r["evidence_excerpt"] or "",
                }
            out.append(
                Reading(
                    label=r["label"],
                    value=r["value"],
                    severity=r["severity"],
                    confidence=r["confidence"],
                    evidence=evidence,
                    linked_span_id=r["linked_span_id"],
                    reading_id=r["reading_id"],
                    span_id=r["span_id"],
                    session_id=r["session_id"],
                    endpoint_id=r["endpoint_id"],
                    sensor=r["sensor"],
                    sensor_version=r["sensor_version"],
                    model_version=r["model_version"],
                    fallback=r["fallback"],
                    created_at=r["created_at"],
                )
            )
        return out

    @staticmethod
    def _finding_from_row(row: Mapping[str, Any]) -> Finding:
        data = {c: row[c] for c in FINDING_COLUMNS if c != "text_json"}
        text = _load(row["text_json"])
        data["text"] = FindingText(**text) if text else None
        return Finding(**data)

    def upsert_finding(self, finding: Finding) -> Finding:
        """Insert, or merge into the finding with the same ``(session_id, group_key)``.

        Merge: keep the stored finding_id, first_reading, created_at, state and verdict;
        add occurrences; take the higher severity and confidence; take the incoming
        last_reading; fill text/step/link/endpoint when the stored row has none.
        """
        now = _now()
        with self.transaction() as con:
            cur = con.execute(
                "SELECT * FROM findings WHERE session_id = ? AND group_key = ?",
                [finding.session_id, finding.group_key],
            )
            cols = [d[0] for d in cur.description]
            row = cur.fetchone()
            if row is None:
                merged = finding.model_copy(
                    update={
                        "created_at": finding.created_at or now,
                        "updated_at": finding.updated_at or now,
                    }
                )
            else:
                old = self._finding_from_row(dict(zip(cols, row, strict=True)))
                sev = max(old.severity, finding.severity, key=lambda s: s.rank)
                merged = old.model_copy(
                    update={
                        "severity": sev,
                        "confidence": max(old.confidence, finding.confidence),
                        "occurrences": old.occurrences + finding.occurrences,
                        "last_reading": finding.last_reading or old.last_reading,
                        "text": old.text or finding.text,
                        "step": old.step if old.step is not None else finding.step,
                        "linked_span_id": old.linked_span_id or finding.linked_span_id,
                        "endpoint_id": old.endpoint_id or finding.endpoint_id,
                        "updated_at": finding.updated_at or now,
                    }
                )
                con.execute("DELETE FROM findings WHERE finding_id = ?", [old.finding_id])
            data = merged.model_dump(mode="python")
            data["text_json"] = _dump(merged.text.model_dump()) if merged.text else None
            values = [
                v.value if hasattr(v, "value") else v for v in (data[c] for c in FINDING_COLUMNS)
            ]
            con.execute(
                f"INSERT INTO findings ({', '.join(FINDING_COLUMNS)}) "
                f"VALUES ({', '.join('?' for _ in FINDING_COLUMNS)})",
                values,
            )
        return merged

    def get_finding(self, finding_id: str) -> Finding | None:
        row = self._one("SELECT * FROM findings WHERE finding_id = ?", [finding_id])
        return None if row is None else self._finding_from_row(row)

    def list_findings(
        self,
        *,
        session_id: str | None = None,
        state: str | None = None,
        min_severity: str | None = None,
        limit: int = 500,
    ) -> list[Finding]:
        conds, params = [], []
        if session_id:
            conds.append("session_id = ?")
            params.append(session_id)
        if state:
            conds.append("state = ?")
            params.append(state)
        if min_severity:
            allowed = [s for s, r in _SEVERITY_ORDER.items() if r >= _SEVERITY_ORDER[min_severity]]
            conds.append(f"severity IN ({', '.join('?' for _ in allowed)})")
            params += allowed
        where = f"WHERE {' AND '.join(conds)}" if conds else ""
        rows = self.query(
            f"SELECT * FROM findings {where} ORDER BY CASE severity WHEN 'high' THEN 0 "
            "WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END, confidence DESC, created_at "
            "LIMIT ?",
            [*params, limit],
        )
        return [self._finding_from_row(r) for r in rows]

    def set_verdict(
        self, finding_id: str, verdict: str, by: str | None = None, note: str | None = None
    ) -> Finding | None:
        """Store a reviewer verdict; the finding state follows it."""
        with self.transaction() as con:
            con.execute(
                "UPDATE findings SET verdict = ?, state = ?, verdict_by = ?, verdict_at = ?, "
                "verdict_note = ?, updated_at = ? WHERE finding_id = ?",
                [verdict, verdict, by, _now(), note, _now(), finding_id],
            )
        return self.get_finding(finding_id)

    # --- endpoints ------------------------------------------------------------------------

    @staticmethod
    def _endpoint_from_row(row: Mapping[str, Any]) -> EndpointRecord:
        return EndpointRecord(**{c: row[c] for c in ENDPOINT_COLUMNS})

    def upsert_endpoint(self, endpoint: EndpointRecord) -> None:
        """Insert or update an endpoint (manifest sync). The runtime call count is kept."""
        data = endpoint.model_dump()
        values = [
            v.value if hasattr(v, "value") else v for v in (data[c] for c in ENDPOINT_COLUMNS)
        ]
        updates = ", ".join(
            f"{c} = excluded.{c}" for c in ENDPOINT_COLUMNS if c not in ("endpoint_id", "calls")
        )
        with self.transaction() as con:
            con.execute(
                f"INSERT INTO endpoints ({', '.join(ENDPOINT_COLUMNS)}) "
                f"VALUES ({', '.join('?' for _ in ENDPOINT_COLUMNS)}) "
                f"ON CONFLICT (endpoint_id) DO UPDATE SET {updates}",
                values,
            )

    def insert_endpoint_if_absent(self, endpoint: EndpointRecord) -> bool:
        with self.transaction() as con:
            if con.execute(
                "SELECT 1 FROM endpoints WHERE endpoint_id = ?", [endpoint.endpoint_id]
            ).fetchone():
                return False
            self.upsert_endpoint(endpoint)
        return True

    def get_endpoint(self, endpoint_id: str) -> EndpointRecord | None:
        row = self._one("SELECT * FROM endpoints WHERE endpoint_id = ?", [endpoint_id])
        return None if row is None else self._endpoint_from_row(row)

    def get_endpoints(self, endpoint_ids: Iterable[str]) -> dict[str, EndpointRecord]:
        ids = list(set(endpoint_ids))
        if not ids:
            return {}
        rows = self.query(
            f"SELECT * FROM endpoints WHERE endpoint_id IN ({', '.join('?' for _ in ids)})", ids
        )
        return {r["endpoint_id"]: self._endpoint_from_row(r) for r in rows}

    def list_endpoints(self, repo_id: str | None = None) -> list[EndpointRecord]:
        if repo_id:
            rows = self.query("SELECT * FROM endpoints WHERE repo_id = ? ORDER BY name", [repo_id])
        else:
            rows = self.query("SELECT * FROM endpoints ORDER BY repo_id, name")
        return [self._endpoint_from_row(r) for r in rows]

    def record_endpoint_calls(self, counts: Mapping[str, int]) -> None:
        """Add runtime calls per endpoint; a provisional endpoint becomes active."""
        with self.transaction() as con:
            for endpoint_id, n in counts.items():
                con.execute(
                    "UPDATE endpoints SET calls = calls + ?, status = CASE WHEN status = "
                    "'provisional' THEN 'active' ELSE status END WHERE endpoint_id = ?",
                    [n, endpoint_id],
                )

    def record_rename(
        self,
        endpoint_id: str,
        old_name: str | None,
        new_name: str,
        source: str,
        commit_sha: str | None,
    ) -> None:
        with self.transaction() as con:
            con.execute(
                "INSERT INTO endpoint_name_history VALUES (?, ?, ?, ?, ?, ?)",
                [endpoint_id, old_name, new_name, source, commit_sha, _now()],
            )

    def name_history(self, endpoint_id: str) -> list[dict[str, Any]]:
        return self.query(
            "SELECT * FROM endpoint_name_history WHERE endpoint_id = ? ORDER BY changed_at",
            [endpoint_id],
        )

    # --- scans ----------------------------------------------------------------------------

    def insert_scan(self, report: ScanReport) -> None:
        with self.transaction() as con:
            con.execute(
                "INSERT INTO scans VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT (scan_id) "
                "DO UPDATE SET status = excluded.status, finished_at = excluded.finished_at, "
                "branch = excluded.branch, coverage_before = excluded.coverage_before, "
                "coverage_after = excluded.coverage_after, report_json = excluded.report_json",
                [
                    report.scan_id,
                    report.repo_id,
                    report.commit_sha,
                    report.type,
                    report.status,
                    report.branch,
                    report.started_at,
                    report.finished_at,
                    report.coverage_before,
                    report.coverage_after,
                    report.model_dump_json(),
                ],
            )

    def get_scan(self, scan_id: str) -> ScanReport | None:
        row = self._one("SELECT report_json FROM scans WHERE scan_id = ?", [scan_id])
        return None if row is None else ScanReport.model_validate_json(row["report_json"])

    def list_scans(self, repo_id: str | None = None, limit: int = 100) -> list[ScanReport]:
        where, params = ("WHERE repo_id = ?", [repo_id]) if repo_id else ("", [])
        rows = self.query(
            f"SELECT report_json FROM scans {where} ORDER BY started_at DESC LIMIT ?",
            [*params, limit],
        )
        return [ScanReport.model_validate_json(r["report_json"]) for r in rows]

    # --- unfitted events, proxy matches, coverage -----------------------------------------

    def bump_unfitted_event(
        self,
        *,
        event_key: str,
        kind: str,
        span_id: str,
        seen_at: datetime,
        repo_id: str | None = None,
        session_id: str | None = None,
        model: str | None = None,
        frame: Mapping[str, Any] | None = None,
    ) -> tuple[str, bool]:
        """Count one more occurrence of an unfitted frame/span. Returns (event_id, created)."""
        frame = frame or {}
        with self.transaction() as con:
            row = con.execute(
                "SELECT event_id FROM unfitted_events WHERE event_key = ?", [event_key]
            ).fetchone()
            if row:
                con.execute(
                    "UPDATE unfitted_events SET occurrences = occurrences + 1, last_span_id = ?, "
                    "last_seen = greatest(last_seen, ?), frame_line = coalesce(?, frame_line), "
                    "status = 'open' WHERE event_key = ?",
                    [span_id, seen_at, frame.get("line"), event_key],
                )
                return row[0], False
            event_id = _new_id("uf")
            con.execute(
                "INSERT INTO unfitted_events (event_id, event_key, kind, repo_id, session_id, "
                "model, frame_file, frame_function, frame_line, occurrences, first_span_id, "
                "last_span_id, first_seen, last_seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, "
                "?, ?)",
                [
                    event_id,
                    event_key,
                    kind,
                    repo_id,
                    session_id,
                    model,
                    frame.get("file"),
                    frame.get("function"),
                    frame.get("line"),
                    span_id,
                    span_id,
                    seen_at,
                    seen_at,
                ],
            )
            return event_id, True

    def set_bypass_event(
        self,
        *,
        event_key: str,
        repo_id: str | None,
        model: str | None,
        occurrences: int,
        session_id: str | None,
        first_span_id: str | None,
        last_span_id: str | None,
        first_seen: datetime | None,
        last_seen: datetime | None,
    ) -> tuple[str | None, bool]:
        """Set a bypass event's count to the current number of unmatched proxy spans.

        Zero resolves an existing event. Returns (event_id, created)."""
        with self.transaction() as con:
            row = con.execute(
                "SELECT event_id FROM unfitted_events WHERE event_key = ?", [event_key]
            ).fetchone()
            if occurrences <= 0:
                if row:
                    con.execute(
                        "UPDATE unfitted_events SET occurrences = 0, status = 'resolved' "
                        "WHERE event_key = ?",
                        [event_key],
                    )
                return (row[0] if row else None), False
            if row:
                con.execute(
                    "UPDATE unfitted_events SET occurrences = ?, status = 'open', "
                    "last_span_id = ?, last_seen = ? WHERE event_key = ?",
                    [occurrences, last_span_id, last_seen, event_key],
                )
                return row[0], False
            event_id = _new_id("uf")
            con.execute(
                "INSERT INTO unfitted_events (event_id, event_key, kind, repo_id, session_id, "
                "model, occurrences, first_span_id, last_span_id, first_seen, last_seen) "
                "VALUES (?, ?, 'bypass', ?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    event_id,
                    event_key,
                    repo_id,
                    session_id,
                    model,
                    occurrences,
                    first_span_id,
                    last_span_id,
                    first_seen,
                    last_seen,
                ],
            )
            return event_id, True

    def list_unfitted_events(
        self, *, kind: str | None = None, status: str | None = "open"
    ) -> list[dict[str, Any]]:
        conds, params = [], []
        if kind:
            conds.append("kind = ?")
            params.append(kind)
        if status:
            conds.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(conds)}" if conds else ""
        return self.query(
            f"SELECT * FROM unfitted_events {where} ORDER BY first_seen, event_id", params
        )

    def replace_proxy_matches(self, rows: Sequence[Mapping[str, Any]]) -> None:
        if not rows:
            return
        now = _now()
        with self.transaction() as con:
            for r in rows:
                con.execute(
                    "INSERT INTO proxy_matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (proxy_span_id) DO UPDATE SET sdk_span_id = excluded.sdk_span_id,"
                    " method = excluded.method, ambiguous = excluded.ambiguous, "
                    "repo_id = excluded.repo_id, session_id = excluded.session_id, "
                    "model = excluded.model, updated_at = excluded.updated_at",
                    [
                        r["proxy_span_id"],
                        r.get("sdk_span_id"),
                        r.get("method"),
                        bool(r.get("ambiguous")),
                        r.get("repo_id"),
                        r.get("session_id"),
                        r.get("model"),
                        r["started_at"],
                        now,
                    ],
                )

    def proxy_matches(self, repo_id: str | None = None) -> list[dict[str, Any]]:
        where, params = ("WHERE repo_id = ?", [repo_id]) if repo_id else ("", [])
        return self.query(
            f"SELECT * FROM proxy_matches {where} ORDER BY started_at, proxy_span_id", params
        )

    def proxy_matches_for(self, proxy_span_ids: Iterable[str]) -> list[dict[str, Any]]:
        ids = list(set(proxy_span_ids))
        if not ids:
            return []
        return self.query(
            f"SELECT * FROM proxy_matches WHERE proxy_span_id IN ({', '.join('?' for _ in ids)})",
            ids,
        )

    def unmatched_proxy_groups(self) -> dict[tuple[str | None, str | None], dict[str, Any]]:
        """Unmatched proxy spans grouped by (repo_id, model) with counts and first/last."""
        rows = self.query(
            "SELECT repo_id, model, count(*) AS n, min(started_at) AS first_seen, "
            "max(started_at) AS last_seen, arg_min(proxy_span_id, started_at) AS first_span_id, "
            "arg_max(proxy_span_id, started_at) AS last_span_id, "
            "arg_min(session_id, started_at) AS session_id "
            "FROM proxy_matches WHERE sdk_span_id IS NULL GROUP BY repo_id, model"
        )
        return {(r["repo_id"], r["model"]): r for r in rows}

    def refresh_coverage(self, window_s: int, repo_ids: Iterable[str | None] | None = None) -> None:
        """Recompute coverage windows (matched / all proxy spans) for the given repos."""
        with self.transaction() as con:
            if repo_ids is None:
                con.execute("DELETE FROM coverage_windows WHERE window_s = ?", [window_s])
                where, params = "", []
            else:
                repos = sorted({r or "unknown" for r in repo_ids})
                if not repos:
                    return
                marks = ", ".join("?" for _ in repos)
                con.execute(
                    f"DELETE FROM coverage_windows WHERE window_s = ? AND repo_id IN ({marks})",
                    [window_s, *repos],
                )
                where, params = f"WHERE coalesce(repo_id, 'unknown') IN ({marks})", repos
            con.execute(
                f"""
                INSERT INTO coverage_windows
                SELECT coalesce(repo_id, 'unknown') AS repo,
                       to_timestamp(floor(epoch(started_at) / ?) * ?) AS window_start,
                       ? AS window_s,
                       count(*) AS proxy_spans,
                       count(sdk_span_id) AS matched,
                       count(sdk_span_id) / count(*) AS coverage,
                       ? AS updated_at
                FROM proxy_matches {where}
                GROUP BY repo, window_start
                """,
                [window_s, window_s, window_s, _now(), *params],
            )

    def coverage_windows(self, repo_id: str | None = None) -> list[dict[str, Any]]:
        where, params = ("WHERE repo_id = ?", [repo_id]) if repo_id else ("", [])
        return self.query(
            f"SELECT * FROM coverage_windows {where} ORDER BY repo_id, window_start", params
        )

    def coverage(self, repo_id: str | None = None) -> dict[str, dict[str, Any]]:
        """Overall coverage per repo: ``{repo: {proxy_spans, matched, coverage}}``."""
        where, params = (
            ("WHERE coalesce(repo_id, 'unknown') = ?", [repo_id]) if repo_id else ("", [])
        )
        rows = self.query(
            "SELECT coalesce(repo_id, 'unknown') AS repo, count(*) AS proxy_spans, "
            f"count(sdk_span_id) AS matched FROM proxy_matches {where} GROUP BY repo ORDER BY repo",
            params,
        )
        return {
            r["repo"]: {
                "proxy_spans": int(r["proxy_spans"]),
                "matched": int(r["matched"]),
                "coverage": r["matched"] / r["proxy_spans"] if r["proxy_spans"] else None,
            }
            for r in rows
        }

    # --- unmapped input -------------------------------------------------------------------

    def insert_extra(
        self, *, source: str, kind: str, session_id: str | None, payload: Any, extra_id: str
    ) -> bool:
        """Store an accepted-but-unmapped input (redacted). False if already stored."""
        with self.transaction() as con:
            if con.execute("SELECT 1 FROM ingest_extra WHERE extra_id = ?", [extra_id]).fetchone():
                return False
            con.execute(
                "INSERT INTO ingest_extra VALUES (?, ?, ?, ?, ?, ?)",
                [extra_id, source, kind, session_id, _dump(payload), _now()],
            )
        return True

    def list_extra(self, source: str | None = None) -> list[dict[str, Any]]:
        where, params = ("WHERE source = ?", [source]) if source else ("", [])
        rows = self.query(f"SELECT * FROM ingest_extra {where} ORDER BY received_at", params)
        for r in rows:
            r["payload"] = _load(r["payload"])
        return rows

    # --- demo jobs and reset (M13) ----------------------------------------------------------

    DEMO_JOB_COLUMNS = (
        "job_id",
        "target",
        "action",
        "mode",
        "status",
        "steps",
        "session_id",
        "created_at",
        "started_at",
        "finished_at",
        "error",
        "result",
        "parent_id",
    )

    def upsert_demo_job(self, job: Mapping[str, Any]) -> None:
        """Insert or replace one ``demo_jobs`` row (``steps``/``result`` stored as JSON)."""
        cols = self.DEMO_JOB_COLUMNS
        values = [_dump(job.get(c)) if c in ("steps", "result") else job.get(c) for c in cols]
        updates = ", ".join(f"{c} = excluded.{c}" for c in cols if c != "job_id")
        with self.transaction() as con:
            con.execute(
                f"INSERT INTO demo_jobs ({', '.join(cols)}) VALUES "
                f"({', '.join('?' for _ in cols)}) ON CONFLICT (job_id) DO UPDATE SET {updates}",
                values,
            )

    def get_demo_job(self, job_id: str) -> dict[str, Any] | None:
        row = self._one("SELECT * FROM demo_jobs WHERE job_id = ?", [job_id])
        if row is not None:
            row["steps"] = _load(row["steps"]) or []
            row["result"] = _load(row.get("result"))
        return row

    def list_demo_jobs(self, limit: int = 100) -> list[dict[str, Any]]:
        rows = self.query(
            "SELECT * FROM demo_jobs ORDER BY created_at DESC, job_id LIMIT ?", [limit]
        )
        for r in rows:
            r["steps"] = _load(r["steps"]) or []
            r["result"] = _load(r.get("result"))
        return rows

    # Tables a demo reset empties. Scans and endpoints are kept with ``keep_scans``.
    RESET_TABLES = (
        "readings",
        "findings",
        "spans",
        "payloads",
        "sessions",
        "unfitted_events",
        "proxy_matches",
        "coverage_windows",
        "ingest_extra",
        "demo_jobs",
    )
    SCAN_TABLES = ("scans", "endpoints", "endpoint_name_history")

    def clear_demo_data(self, *, keep_scans: bool = False) -> dict[str, int]:
        """Empty captured data (sessions, spans, readings, findings, ...) for a demo reset;
        with ``keep_scans`` the scan history and endpoints stay. Returns rows removed."""
        tables = list(self.RESET_TABLES) + ([] if keep_scans else list(self.SCAN_TABLES))
        removed: dict[str, int] = {}
        with self.transaction() as con:
            existing = {
                r[0]
                for r in con.execute("SELECT table_name FROM information_schema.tables").fetchall()
            }
            for t in tables:
                if t not in existing:
                    continue
                removed[t] = int(con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])
                con.execute(f"DELETE FROM {t}")
        return removed
