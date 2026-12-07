"""Claude Code OpenTelemetry → Telltale (M11-T04).

Claude Code exports logs (events) and metrics over OTLP (monitoring docs; payload shapes
checked against a recorded v2.1.337 export, ``tests/data/claude_code_otel_*.json``).
The collector forwards them to this router (``deploy/otel-collector.yaml``); M09 mounts it:
``app.include_router(create_claude_code_otel_router(service))``.

- ``POST /ingest/claude-code/v1/logs``: each ``claude_code.api_request`` event becomes one
  ``llm_call`` span (model, input/output/cache tokens, latency, ``claude_code.cost_usd``),
  in the Claude Code session (``session.id``), same trace as the hook spans, capture layer
  L4. Span IDs derive from the request ID, so a re-delivered export is stored once. The
  session's reported cost is then set to the sum of Claude Code's own per-request cost
  (DECISIONS.md M03-Q1: Claude Code uses its own reported cost) and rollups refreshed.
  Other events (prompts, tool results, plugins, ...) are already covered by hooks: counted
  and skipped.
- ``POST /ingest/claude-code/v1/metrics``: fallback for sessions that have no
  ``api_request`` events (e.g. logs exporter off): ``claude_code.cost.usage`` sets the
  session's reported cost (cumulative points: latest value per series; delta points:
  summed once per point). Token metrics are not turned into spans (no per-request detail).
- A session seen first through OTel is created with source ``claude_code.otel``.

JSON and protobuf bodies (gzip/deflate) are accepted; 400 for malformed input, 415 for an
unsupported content type.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from telltale_claude_code.transcript import trace_id_for

OTEL_SESSION_SOURCE = "claude_code.otel"
API_REQUEST = "claude_code.api_request"
SPAN_NAME = "claude_code.api_request"
COST_METRIC = "claude_code.cost.usage"
TOKEN_METRIC = "claude_code.token.usage"
CUMULATIVE = (2, "2", "AGGREGATION_TEMPORALITY_CUMULATIVE")


# --- OTLP value helpers --------------------------------------------------------------------


def _value(v: Any) -> Any:
    """Plain value of an OTLP ``AnyValue`` (JSON or MessageToDict form)."""
    if not isinstance(v, dict) or not v:
        return None
    if "stringValue" in v:
        return v["stringValue"]
    if "intValue" in v:
        try:
            return int(v["intValue"])
        except (TypeError, ValueError):
            return None
    if "doubleValue" in v:
        return float(v["doubleValue"])
    if "boolValue" in v:
        return bool(v["boolValue"])
    if "arrayValue" in v:
        return [_value(x) for x in v["arrayValue"].get("values", [])]
    return None


def attrs_of(items: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for a in items or []:
        if isinstance(a, dict) and "key" in a:
            out[a["key"]] = _value(a.get("value"))
    return out


def _num(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    n = _num(value)
    return int(n) if n is not None and n >= 0 else None


def _ns_of(iso: Any, fallback: Any) -> int:
    if isinstance(iso, str) and iso:
        try:
            return int(datetime.fromisoformat(iso.replace("Z", "+00:00")).timestamp() * 1e6) * 1000
        except ValueError:
            pass
    try:
        return int(fallback)
    except (TypeError, ValueError):
        return 0


def _hex(text: str, n: int) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:n]


def _attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        v: dict[str, Any] = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    elif isinstance(value, float):
        v = {"doubleValue": value}
    else:
        v = {"stringValue": str(value)}
    return {"key": key, "value": v}


# --- logs → spans --------------------------------------------------------------------------


@dataclass
class LogsResult:
    spans: list[dict[str, Any]] = field(default_factory=list)
    sessions: set[str] = field(default_factory=set)
    skipped: dict[str, int] = field(default_factory=dict)


def iter_log_records(doc: dict[str, Any]) -> Iterable[tuple[dict, dict]]:
    for rl in doc.get("resourceLogs") or []:
        resource = attrs_of((rl.get("resource") or {}).get("attributes"))
        for sl in rl.get("scopeLogs") or []:
            for rec in sl.get("logRecords") or []:
                yield resource, rec


def event_name(rec: dict[str, Any], attrs: dict[str, Any]) -> str:
    body = _value(rec.get("body"))
    if isinstance(body, str) and body:
        return body
    name = attrs.get("event.name")
    return f"claude_code.{name}" if name else ""


def api_request_span(resource: dict, rec: dict, attrs: dict) -> dict[str, Any] | None:
    """OTLP span (JSON) for one ``claude_code.api_request`` event; None without a session."""
    session = attrs.get("session.id")
    if not isinstance(session, str) or not session:
        return None
    end_ns = _ns_of(attrs.get("event.timestamp"), rec.get("timeUnixNano"))
    duration_ms = _num(attrs.get("duration_ms")) or 0.0
    start_ns = end_ns - int(duration_ms * 1e6)
    request_id = attrs.get("request_id")
    basis = request_id or f"{attrs.get('prompt.id')}|{attrs.get('event.sequence')}|{end_ns}"
    span_attrs: dict[str, Any] = {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "anthropic",
        "gen_ai.conversation.id": session,
        "telltale.session.source": OTEL_SESSION_SOURCE,
        "telltale.event.type": "llm_call",
        "telltale.capture.layer": "L4",
        "telltale.agent": "claude-code",
        "claude_code.capture": "otel",
    }
    model = attrs.get("model")
    if model:
        span_attrs["gen_ai.request.model"] = str(model)
        span_attrs["gen_ai.response.model"] = str(model)
    for key, target in (
        ("input_tokens", "gen_ai.usage.input_tokens"),
        ("output_tokens", "gen_ai.usage.output_tokens"),
        ("cache_read_tokens", "telltale.usage.cache_read"),
        ("cache_creation_tokens", "telltale.usage.cache_write"),
    ):
        n = _int(attrs.get(key))
        if n is not None:
            span_attrs[target] = n
    cost = _num(attrs.get("cost_usd"))
    if cost is not None:
        span_attrs["claude_code.cost_usd"] = cost
    for key in ("request_id", "prompt.id", "query_source", "ttft_ms", "speed", "effort"):
        if attrs.get(key) is not None:
            span_attrs[f"claude_code.{key.replace('.', '_')}"] = attrs[key]
    service = resource.get("service.name") or "claude-code"
    return {
        "_service": service,
        "traceId": trace_id_for(session),
        "spanId": _hex(f"cc|{session}|api_request|{basis}", 16),
        "parentSpanId": "",
        "name": SPAN_NAME,
        "kind": 3,
        "startTimeUnixNano": str(start_ns),
        "endTimeUnixNano": str(end_ns),
        "attributes": [_attr(k, v) for k, v in span_attrs.items()],
        "status": {"code": 1},
    }


def logs_to_spans(doc: dict[str, Any]) -> LogsResult:
    result = LogsResult()
    for resource, rec in iter_log_records(doc):
        attrs = attrs_of(rec.get("attributes"))
        name = event_name(rec, attrs)
        span = api_request_span(resource, rec, attrs) if name == API_REQUEST else None
        if span is None:
            key = name or "unnamed"
            result.skipped[key] = result.skipped.get(key, 0) + 1
            continue
        result.spans.append(span)
        result.sessions.add(str(attrs["session.id"]))
    return result


def spans_document(spans: list[dict[str, Any]]) -> dict[str, Any]:
    by_service: dict[str, list[dict[str, Any]]] = {}
    for s in spans:
        clean = {k: v for k, v in s.items() if k != "_service"}
        by_service.setdefault(str(s.get("_service") or "claude-code"), []).append(clean)
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [_attr("service.name", svc)]},
                "scopeSpans": [{"scope": {"name": "telltale-claude-code-otel"}, "spans": sp}],
            }
            for svc, sp in by_service.items()
        ]
    }


# --- metrics (fallback cost) ---------------------------------------------------------------


@dataclass
class MetricCost:
    """Per-series Claude Code cost from ``claude_code.cost.usage`` (in-process state)."""

    cumulative: dict[tuple[str, ...], float] = field(default_factory=dict)
    delta_points: dict[tuple[str, ...], float] = field(default_factory=dict)
    series_session: dict[str, str] = field(default_factory=dict)

    def add(self, doc: dict[str, Any]) -> set[str]:
        sessions: set[str] = set()
        for rm in doc.get("resourceMetrics") or []:
            for sm in rm.get("scopeMetrics") or []:
                for m in sm.get("metrics") or []:
                    if m.get("name") != COST_METRIC:
                        continue
                    data = m.get("sum") or m.get("gauge") or {}
                    cumulative = data.get("aggregationTemporality") in CUMULATIVE
                    for p in data.get("dataPoints") or []:
                        attrs = attrs_of(p.get("attributes"))
                        session = attrs.get("session.id")
                        value = _num(p.get("asDouble", p.get("asInt")))
                        if not isinstance(session, str) or not session or value is None:
                            continue
                        series = json.dumps(sorted(attrs.items()), default=str)
                        self.series_session[series] = session
                        if cumulative:
                            key = (series, str(p.get("startTimeUnixNano")))
                            self.cumulative[key] = max(self.cumulative.get(key, 0.0), value)
                        else:
                            start, end = p.get("startTimeUnixNano"), p.get("timeUnixNano")
                            self.delta_points[(series, str(start), str(end))] = value
                        sessions.add(session)
        return sessions

    def session_cost(self, session: str) -> float:
        total = 0.0
        for store in (self.cumulative, self.delta_points):
            for key, value in store.items():
                if self.series_session.get(key[0]) == session:
                    total += value
        return total


# --- decoding ------------------------------------------------------------------------------


def decode(body: bytes, content_type: str | None, encoding: str | None, kind: str) -> dict:
    """OTLP logs/metrics request → JSON-shaped dict. Raises M03's IngestError types."""
    from telltale_server.ingest.otlp import (
        JSON_TYPES,
        PROTOBUF_TYPES,
        IngestError,
        UnsupportedMediaType,
        decompress,
    )

    ctype = (content_type or "application/json").split(";")[0].strip().lower()
    data = decompress(body, encoding)
    if ctype in JSON_TYPES:
        try:
            doc = json.loads(data.decode("utf-8") if data else "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IngestError(f"body is not valid JSON: {exc}") from None
    elif ctype in PROTOBUF_TYPES:
        from google.protobuf.json_format import MessageToDict
        from google.protobuf.message import DecodeError

        if kind == "logs":
            from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
                ExportLogsServiceRequest as Req,
            )
        else:
            from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
                ExportMetricsServiceRequest as Req,
            )
        req = Req()
        try:
            req.ParseFromString(data)
        except DecodeError as exc:
            raise IngestError(f"body is not a valid OTLP protobuf message: {exc}") from None
        doc = MessageToDict(req)
    else:
        raise UnsupportedMediaType(
            f"unsupported content-type '{ctype}' (use application/json or application/x-protobuf)"
        )
    if not isinstance(doc, dict):
        raise IngestError("OTLP body must be a JSON object")
    return doc


# --- service glue --------------------------------------------------------------------------


class ClaudeCodeOtel:
    """Applies Claude Code OTel exports to M03's ``IngestService`` and its storage."""

    def __init__(self, service: Any):
        self.service = service
        self.metric_cost = MetricCost()

    @property
    def storage(self) -> Any:
        return self.service.storage

    def _api_costs(self, sessions: Iterable[str]) -> dict[str, float]:
        ids = sorted(set(sessions))
        if not ids:
            return {}
        marks = ", ".join("?" for _ in ids)
        rows = self.storage.query(
            f"SELECT session_id, extra FROM spans WHERE name = ? AND session_id IN ({marks})",
            [SPAN_NAME, *ids],
        )
        totals: dict[str, float] = {}
        for r in rows:
            extra = r.get("extra")
            if isinstance(extra, str):
                try:
                    extra = json.loads(extra)
                except ValueError:
                    extra = {}
            cost = _num((extra or {}).get("claude_code.cost_usd"))
            if cost is not None:
                totals[r["session_id"]] = totals.get(r["session_id"], 0.0) + cost
        return totals

    def _set_costs(self, costs: dict[str, float]) -> None:
        if not costs:
            return
        with self.storage.transaction():
            for session, cost in costs.items():
                self.storage.set_session_reported_cost(session, round(cost, 10))
            self.storage.refresh_session_rollups(costs)

    async def ingest_logs(self, doc: dict[str, Any]) -> dict[str, Any]:
        import asyncio

        res = logs_to_spans(doc)
        accepted = duplicates = 0
        if res.spans:
            body = json.dumps(spans_document(res.spans)).encode("utf-8")
            result = await self.service.ingest_otlp(body, "application/json")
            accepted, duplicates = result.accepted, result.duplicates
            await asyncio.to_thread(self._set_costs, self._api_costs(res.sessions))
        return {
            "accepted": accepted,
            "duplicates": duplicates,
            "sessions": sorted(res.sessions),
            "skipped_events": res.skipped,
        }

    def ingest_metrics_sync(self, doc: dict[str, Any]) -> dict[str, Any]:
        from datetime import UTC

        sessions = self.metric_cost.add(doc)
        with_api = set(self._api_costs(sessions))
        fallback = {s: self.metric_cost.session_cost(s) for s in sessions - with_api}
        now = datetime.now(UTC)
        for session in fallback:
            self.storage.ensure_session(
                session, source=OTEL_SESSION_SOURCE, started_at=now, agent="claude-code"
            )
        self._set_costs(fallback)
        return {"sessions": sorted(sessions), "cost_from_metrics": sorted(fallback)}


def create_claude_code_otel_router(service: Any) -> APIRouter:
    """FastAPI router for Claude Code OTel at ``/ingest/claude-code/v1/{logs,metrics}``."""
    import asyncio

    from telltale_server.ingest.otlp import PROTOBUF_TYPES, IngestError, UnsupportedMediaType

    otel = ClaudeCodeOtel(service)
    router = APIRouter(prefix="/ingest/claude-code", tags=["ingest"])

    def _is_proto(request: Request) -> bool:
        ctype = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
        return ctype in PROTOBUF_TYPES

    async def _decode(request: Request, kind: str) -> dict | Response:
        try:
            return decode(
                await request.body(),
                request.headers.get("content-type"),
                request.headers.get("content-encoding"),
                kind,
            )
        except UnsupportedMediaType as exc:
            return JSONResponse({"detail": str(exc)}, status_code=415)
        except IngestError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)

    def _ok(request: Request, kind: str, body: dict[str, Any]) -> Response:
        if _is_proto(request):
            if kind == "logs":
                from opentelemetry.proto.collector.logs.v1.logs_service_pb2 import (
                    ExportLogsServiceResponse as Resp,
                )
            else:
                from opentelemetry.proto.collector.metrics.v1.metrics_service_pb2 import (
                    ExportMetricsServiceResponse as Resp,
                )
            return Response(Resp().SerializeToString(), media_type="application/x-protobuf")
        return JSONResponse({"partialSuccess": {}, **body})

    @router.post("/v1/logs")
    async def logs(request: Request) -> Response:
        doc = await _decode(request, "logs")
        if isinstance(doc, Response):
            return doc
        try:
            body = await otel.ingest_logs(doc)
        except IngestError as exc:
            return JSONResponse({"detail": str(exc)}, status_code=400)
        return _ok(request, "logs", body)

    @router.post("/v1/metrics")
    async def metrics(request: Request) -> Response:
        doc = await _decode(request, "metrics")
        if isinstance(doc, Response):
            return doc
        body = await asyncio.to_thread(otel.ingest_metrics_sync, doc)
        return _ok(request, "metrics", body)

    return router
