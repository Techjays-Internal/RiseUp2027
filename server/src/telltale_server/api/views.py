"""Shape stored rows into the API's JSON views (``core/api/openapi.yaml``).

Shared by the REST routes, the SSE worker events and the reports, so a finding looks the
same everywhere. Content fields are re-redacted on the way out (defence in depth: ingest
already redacts on arrival, M03-D8).
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from telltale_core.models import (
    EndpointRecord,
    Finding,
    PayloadRecord,
    Reading,
    SensorContext,
    SpanRecord,
)
from telltale_core.patterns import redact
from telltale_sensors.grouping import group_key
from telltale_sensors.spans import endpoint_name
from telltale_server.storage.duckdb_store import SPAN_COLUMNS, DuckDBStorage

SEVERITY_SQL = "CASE {col} WHEN 'high' THEN 0 WHEN 'medium' THEN 1 WHEN 'low' THEN 2 ELSE 3 END"
# Ranking (M04-D4): severity, then confidence, then recency.
FINDING_ORDER = (
    f"{SEVERITY_SQL.format(col='f.severity')}, f.confidence DESC, "
    "coalesce(f.updated_at, f.created_at) DESC, f.finding_id"
)


def clean(text: str | None) -> str | None:
    """Redact any secret left in a content string (no-op on already-redacted text)."""
    return None if text is None else redact(text).text


def span_from_row(row: Mapping[str, Any]) -> SpanRecord:
    data = {c: row[c] for c in SPAN_COLUMNS}
    attrs = row.get("attributes")
    data["attributes"] = (json.loads(attrs) if isinstance(attrs, str) else attrs) or {}
    return SpanRecord(**data)


def runtime_name(span: SpanRecord | None, endpoint: EndpointRecord | None) -> str | None:
    """The endpoint's human name: stored name, else the engine's ``<agent> › <tool>``."""
    if endpoint is not None and endpoint.name:
        return endpoint.name
    if span is None:
        return None
    return endpoint_name(SensorContext(span=span, endpoint=endpoint))


def reading_group_key(reading: Reading, span: SpanRecord | None, ep: EndpointRecord | None) -> str:
    """The finding group key this reading belongs to (same rule as the engine's grouper)."""
    key = reading.endpoint_id or runtime_name(span, ep) or "?"
    return group_key(reading, key)


def payload_view(payload: PayloadRecord | None) -> dict[str, Any] | None:
    if payload is None:
        return None
    data = payload.model_dump(mode="json")
    data["input_redacted"] = clean(payload.input_redacted)
    data["output_redacted"] = clean(payload.output_redacted)
    return data


def span_view(
    span: SpanRecord, endpoint_name_: str | None = None, *, attributes: bool = True
) -> dict[str, Any]:
    data = span.model_dump(mode="json")
    data["endpoint_name"] = endpoint_name_
    if attributes:
        data["attributes"] = _redact_tree(data.get("attributes") or {})
    else:
        data.pop("attributes", None)
    return data


def _redact_tree(value: Any) -> Any:
    if isinstance(value, str):
        return clean(value)
    if isinstance(value, dict):
        return {k: _redact_tree(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_redact_tree(v) for v in value]
    return value


def finding_view(
    finding: Finding,
    endpoint_name_: str | None,
    model_version: str | None = None,
    fallback: bool | None = None,
    value: float | None = None,
) -> dict[str, Any]:
    """``FindingSummary``: the stored finding plus endpoint name, title, value and model facts.

    ``value`` is the highest reading value in the group (e.g. a loop's repeat count), the
    same rule as the engine's grouper (``GroupedFinding.value``).
    """
    data = finding.model_dump(mode="json")
    if data.get("text"):
        data["text"] = {k: clean(v) for k, v in data["text"].items()}
    data["endpoint_name"] = endpoint_name_
    data["title"] = finding.text.what if finding.text else finding.label
    data["model_version"] = model_version
    data["fallback"] = bool(fallback)
    data["value"] = value
    return data


class Views:
    """Read-side helpers over storage for routes and reports."""

    def __init__(self, storage: DuckDBStorage) -> None:
        self.storage = storage

    # --- endpoints ----------------------------------------------------------------------

    def endpoints_by_id(self, ids: Iterable[str | None]) -> dict[str, EndpointRecord]:
        return self.storage.get_endpoints({i for i in ids if i})

    # --- findings -----------------------------------------------------------------------

    def finding_summaries(self, findings: Sequence[Finding]) -> list[dict[str, Any]]:
        """Summaries in the given order, with endpoint names and first-reading model facts."""
        if not findings:
            return []
        reading_ids = [f.first_reading for f in findings if f.first_reading]
        facts: dict[str, dict[str, Any]] = {}
        if reading_ids:
            marks = ", ".join("?" for _ in reading_ids)
            rows = self.storage.query(
                "SELECT r.reading_id, r.model_version, r.fallback, s.* FROM readings r "
                f"LEFT JOIN spans s ON s.span_id = r.span_id WHERE r.reading_id IN ({marks})",
                reading_ids,
            )
            facts = {r["reading_id"]: r for r in rows}
        endpoints = self.endpoints_by_id(f.endpoint_id for f in findings)
        values = self.finding_values(findings)
        out = []
        for f in findings:
            row = facts.get(f.first_reading or "")
            span = span_from_row(row) if row and row.get("span_id") else None
            name = runtime_name(span, endpoints.get(f.endpoint_id or ""))
            out.append(
                finding_view(
                    f,
                    name,
                    row.get("model_version") if row else None,
                    row.get("fallback") if row else None,
                    values.get(f.finding_id),
                )
            )
        return out

    def finding_values(self, findings: Sequence[Finding]) -> dict[str, float]:
        """finding_id -> highest reading value in its group (only findings with values)."""
        wanted = {(f.session_id, f.sensor, f.label) for f in findings}
        if not wanted:
            return {}
        sessions = sorted({w[0] for w in wanted})
        marks = ", ".join("?" for _ in sessions)
        rows = self.storage.query(
            "SELECT reading_id, span_id, session_id, endpoint_id, sensor, label, value, "
            "evidence_field, evidence_start, evidence_end, evidence_excerpt FROM readings "
            f"WHERE value IS NOT NULL AND session_id IN ({marks})",
            sessions,
        )
        rows = [r for r in rows if (r["session_id"], r["sensor"], r["label"]) in wanted]
        if not rows:
            return {}
        spans = self.spans_by_id(r["span_id"] for r in rows)
        endpoints = self.endpoints_by_id(s.endpoint_id for s in spans.values())
        by_key = {(f.session_id, f.group_key): f.finding_id for f in findings}
        out: dict[str, float] = {}
        for r in rows:
            evidence = None
            if r["evidence_field"] is not None:
                evidence = {
                    "field": r["evidence_field"],
                    "start": r["evidence_start"],
                    "end": r["evidence_end"],
                    "excerpt": r["evidence_excerpt"] or "",
                }
            reading = Reading(
                label=r["label"],
                value=r["value"],
                severity="info",
                confidence=1.0,
                evidence=evidence,
                sensor=r["sensor"],
                endpoint_id=r["endpoint_id"],
            )
            span = spans.get(r["span_id"] or "")
            ep = endpoints.get(span.endpoint_id or "") if span else None
            fid = by_key.get((r["session_id"], reading_group_key(reading, span, ep)))
            if fid is not None and (fid not in out or r["value"] > out[fid]):
                out[fid] = float(r["value"])
        return out

    def finding_readings(self, finding: Finding) -> list[Reading]:
        """Every stored reading grouped into this finding."""
        readings = [
            r
            for r in self.storage.list_readings(session_id=finding.session_id)
            if r.sensor == finding.sensor and r.label == finding.label
        ]
        spans = self.spans_by_id(r.span_id for r in readings)
        endpoints = self.endpoints_by_id(s.endpoint_id for s in spans.values())
        return [
            r
            for r in readings
            if reading_group_key(
                r,
                spans.get(r.span_id or ""),
                endpoints.get(spans[r.span_id].endpoint_id or "") if r.span_id in spans else None,
            )
            == finding.group_key
        ]

    def spans_by_id(self, ids: Iterable[str | None]) -> dict[str, SpanRecord]:
        wanted = sorted({i for i in ids if i})
        if not wanted:
            return {}
        marks = ", ".join("?" for _ in wanted)
        rows = self.storage.query(f"SELECT * FROM spans WHERE span_id IN ({marks})", wanted)
        return {r["span_id"]: span_from_row(r) for r in rows}

    def finding_detail(self, finding: Finding) -> dict[str, Any]:
        data = self.finding_summaries([finding])[0]
        readings = self.finding_readings(finding)
        data["readings"] = [_reading_view(r) for r in readings]
        span_ids = [r.span_id for r in readings] + [r.linked_span_id for r in readings]
        if finding.linked_span_id:
            span_ids.append(finding.linked_span_id)
        spans = self.spans_by_id(span_ids)
        endpoints = self.endpoints_by_id(s.endpoint_id for s in spans.values())
        ordered = sorted(spans.values(), key=lambda s: (s.started_at, s.span_id))
        data["linked_spans"] = [
            span_view(s, runtime_name(s, endpoints.get(s.endpoint_id or ""))) for s in ordered
        ]
        first = next((r for r in readings if r.reading_id == finding.first_reading), None)
        first = first or (readings[0] if readings else None)
        payload = None
        if first is not None and first.span_id in spans:
            ph = spans[first.span_id].payload_hash
            payload = self.storage.get_payload(ph) if ph else None
        data["evidence_payload"] = payload_view(payload)
        return data

    def span_findings(self, session_id: str) -> dict[str, list[str]]:
        """span_id -> finding IDs whose readings came from that span (one session)."""
        findings = {f.group_key: f.finding_id for f in self._session_findings(session_id)}
        if not findings:
            return {}
        readings = self.storage.list_readings(session_id=session_id)
        spans = self.spans_by_id(r.span_id for r in readings)
        endpoints = self.endpoints_by_id(s.endpoint_id for s in spans.values())
        out: dict[str, list[str]] = {}
        for r in readings:
            span = spans.get(r.span_id or "")
            ep = endpoints.get(span.endpoint_id or "") if span else None
            fid = findings.get(reading_group_key(r, span, ep))
            if fid and r.span_id and fid not in out.setdefault(r.span_id, []):
                out[r.span_id].append(fid)
        return out

    def _session_findings(self, session_id: str) -> list[Finding]:
        return self.storage.list_findings(session_id=session_id, limit=100_000)


def _reading_view(r: Reading) -> dict[str, Any]:
    data = r.model_dump(mode="json")
    if data.get("evidence") and data["evidence"].get("excerpt") is not None:
        data["evidence"]["excerpt"] = clean(data["evidence"]["excerpt"])
    return data
