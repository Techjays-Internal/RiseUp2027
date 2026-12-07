"""Turn decoded spans into storage rows: schema mapping, payload split, redaction.

Attribute mapping and event-type rules come from ``telltale_core.normalize`` (the table
shared with the SDK, DECISIONS.md M00-C13). Ingest adds: column mapping, the split of
redacted content into a content-addressed payload, an ``extra`` dict for attributes the
schema doesn't know, and a second redaction pass (defence in depth: nothing that reaches
storage may contain a raw secret).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import structlog

from telltale_core.models import EndpointRecord, PayloadRecord, SpanRecord
from telltale_core.normalize import derive_event_type, normalize_attributes, parse_json_attr
from telltale_core.patterns import redact
from telltale_core.schema import (
    ALL_ATTRIBUTES,
    GEN_AI_CONVERSATION_ID,
    GEN_AI_PROVIDER_NAME,
    GEN_AI_REQUEST_MODEL,
    GEN_AI_RESPONSE_MODEL,
    GEN_AI_TOOL_NAME,
    GEN_AI_USAGE_INPUT_TOKENS,
    GEN_AI_USAGE_OUTPUT_TOKENS,
    SERVICE_NAME,
    TELLTALE_AGENT,
    TELLTALE_CAPTURE_LAYER,
    TELLTALE_ENDPOINT_ID,
    TELLTALE_EVENT_TYPE,
    TELLTALE_INPUT,
    TELLTALE_LOOP_STEP,
    TELLTALE_OUTPUT,
    TELLTALE_REPO_COMMIT,
    TELLTALE_SESSION_SOURCE,
    TELLTALE_TRUNCATED,
    TELLTALE_UNFITTED_FRAME,
    TELLTALE_USAGE_CACHE_READ,
    TELLTALE_USAGE_CACHE_WRITE,
    UNFITTED,
    CaptureLayer,
    EventType,
)
from telltale_server.ingest.otlp import IngestError, RawSpan

log = structlog.get_logger(__name__)

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)

# Canonical keys that become span columns (or session/payload data) and so are not repeated
# in ``attributes``.
COLUMN_KEYS = frozenset(
    {
        GEN_AI_CONVERSATION_ID,
        GEN_AI_PROVIDER_NAME,
        GEN_AI_REQUEST_MODEL,
        GEN_AI_RESPONSE_MODEL,
        GEN_AI_TOOL_NAME,
        GEN_AI_USAGE_INPUT_TOKENS,
        GEN_AI_USAGE_OUTPUT_TOKENS,
        TELLTALE_USAGE_CACHE_READ,
        TELLTALE_USAGE_CACHE_WRITE,
        TELLTALE_CAPTURE_LAYER,
        TELLTALE_EVENT_TYPE,
        TELLTALE_INPUT,
        TELLTALE_OUTPUT,
        TELLTALE_LOOP_STEP,
        TELLTALE_REPO_COMMIT,
        TELLTALE_SESSION_SOURCE,
    }
)
KNOWN_KEYS = frozenset(ALL_ATTRIBUTES)


def ns_to_datetime(ns: int) -> datetime:
    return _EPOCH + timedelta(microseconds=ns // 1000)


def redact_value(value: Any) -> tuple[Any, int]:
    """Redact every string inside ``value``; returns (clean value, secrets found)."""
    if isinstance(value, str):
        res = redact(value)
        return res.text, len(res.matches)
    if isinstance(value, list):
        out, n = [], 0
        for v in value:
            c, k = redact_value(v)
            out.append(c)
            n += k
        return out, n
    if isinstance(value, dict):
        outd, n = {}, 0
        for key, v in value.items():
            c, k = redact_value(v)
            outd[key] = c
            n += k
        return outd, n
    return value, 0


def as_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, sort_keys=True, default=str)


def payload_hash(input_text: str | None, output_text: str | None) -> str:
    digest = hashlib.sha256(json.dumps([input_text, output_text]).encode("utf-8")).hexdigest()
    return "ph_" + digest[:16]


def build_payload(
    input_text: str | None,
    output_text: str | None,
    *,
    truncated: bool,
    expires_at: datetime | None,
) -> PayloadRecord | None:
    """Content-addressed payload of already-redacted text; None when there is no content."""
    if input_text is None and output_text is None:
        return None
    size = len((input_text or "").encode("utf-8")) + len((output_text or "").encode("utf-8"))
    return PayloadRecord(
        payload_hash=payload_hash(input_text, output_text),
        input_redacted=input_text,
        output_redacted=output_text,
        size_bytes=size,
        truncated=truncated,
        expires_at=expires_at,
    )


@dataclass
class PreparedSpan:
    """A span ready to store, plus what ingest needs around it."""

    span: SpanRecord
    payload: PayloadRecord | None
    extra: dict[str, Any]
    ended_at: datetime | None
    repo_id: str | None
    agent: str | None
    session_source: str
    endpoint_ref: str | None = None  # the endpoint ID the span claims (None/"unfitted")
    unfitted: bool = False
    frame: dict[str, Any] | None = None
    is_proxy: bool = False
    raw_attrs: dict[str, Any] = field(default_factory=dict)
    redactions: int = 0
    unknown_endpoint: bool = False
    cost_usd: float | None = None
    # Hook spans arrive with their final event type (M03-D15); OTLP spans, including
    # Claude Code (L4) spans sent over OTLP by M11, are finalised in finalize_event_type().
    event_type_final: bool = False


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        return None
    return n if n >= 0 else None


def prepare_otlp_span(raw: RawSpan, *, expires_at: datetime | None) -> PreparedSpan:
    """Map one decoded OTLP span to a ``PreparedSpan`` (event type finalised later)."""
    s = raw.span
    # Defence in depth: redact every incoming string before anything is derived from it.
    span_attrs, n_attr = redact_value(raw.attributes)
    resource, n_res = redact_value(raw.resource)
    merged_in = {**resource, **span_attrs}
    canonical, extra = normalize_attributes(span_attrs)
    # Unknown gen_ai.* / telltale.* keys (e.g. gen_ai.prompt.0.role) are extras too.
    for key in [k for k in canonical if k not in KNOWN_KEYS]:
        extra[key] = canonical.pop(key)
    resource_commit = resource.get(TELLTALE_REPO_COMMIT)

    start = ns_to_datetime(s["startTimeUnixNano"])
    end = ns_to_datetime(s["endTimeUnixNano"])
    layer = canonical.get(TELLTALE_CAPTURE_LAYER)
    try:
        capture_layer = CaptureLayer(str(layer)) if layer else None
    except ValueError:
        extra[TELLTALE_CAPTURE_LAYER] = layer
        capture_layer = None
    is_proxy = capture_layer is CaptureLayer.L0

    session_id = canonical.get(GEN_AI_CONVERSATION_ID)
    session_source = str(canonical.get(TELLTALE_SESSION_SOURCE) or "otlp")
    if not session_id:
        session_id, session_source = f"trace-{s['traceId']}", "trace_id"

    endpoint_ref = canonical.get(TELLTALE_ENDPOINT_ID)
    endpoint_ref = str(endpoint_ref) if endpoint_ref else None
    unfitted = endpoint_ref == UNFITTED
    frame = None
    if TELLTALE_UNFITTED_FRAME in canonical:
        parsed = parse_json_attr(canonical[TELLTALE_UNFITTED_FRAME])
        frame = parsed if isinstance(parsed, dict) else None

    attributes = {
        k: v
        for k, v in canonical.items()
        if k not in COLUMN_KEYS and not (k == TELLTALE_ENDPOINT_ID and not unfitted)
    }
    service = resource.get(SERVICE_NAME)
    if service and not is_proxy and TELLTALE_AGENT not in attributes:
        # Keep the agent's identity on the stored span: per-agent sensors (token spike, loop
        # steps) read it from the span, and `service.name` is a resource attribute that is
        # otherwise dropped (found at the M12 merge gate).
        attributes[TELLTALE_AGENT] = str(service)

    input_text = as_text(canonical.get(TELLTALE_INPUT))
    output_text = as_text(canonical.get(TELLTALE_OUTPUT))
    name, n_name = redact_value(s.get("name") or None)
    redactions = n_attr + n_res + n_name
    payload = build_payload(
        input_text,
        output_text,
        truncated=bool(canonical.get(TELLTALE_TRUNCATED)),
        expires_at=expires_at,
    )

    status_code = (s.get("status") or {}).get("code")
    status = "error" if status_code in (2, "2", "STATUS_CODE_ERROR") else "ok"
    model = canonical.get(GEN_AI_RESPONSE_MODEL) or canonical.get(GEN_AI_REQUEST_MODEL)
    loop_step = _to_int(canonical.get(TELLTALE_LOOP_STEP))

    try:
        span = SpanRecord(
            span_id=s["spanId"],
            trace_id=s["traceId"],
            parent_span_id=s["parentSpanId"] or None,
            session_id=str(session_id),
            endpoint_id=None if unfitted else endpoint_ref,
            event_type=EventType.TOOL_CALL,  # finalised in finalize_event_type()
            name=name,
            provider=canonical.get(GEN_AI_PROVIDER_NAME),
            model=str(model) if model else None,
            tool_name=canonical.get(GEN_AI_TOOL_NAME),
            capture_layer=capture_layer,
            input_tokens=_to_int(canonical.get(GEN_AI_USAGE_INPUT_TOKENS)),
            output_tokens=_to_int(canonical.get(GEN_AI_USAGE_OUTPUT_TOKENS)),
            cache_read=_to_int(canonical.get(TELLTALE_USAGE_CACHE_READ)),
            cache_write=_to_int(canonical.get(TELLTALE_USAGE_CACHE_WRITE)),
            latency_ms=(s["endTimeUnixNano"] - s["startTimeUnixNano"]) / 1e6,
            status=status,
            loop_step=loop_step,
            commit_sha=canonical.get(TELLTALE_REPO_COMMIT) or resource_commit,
            payload_hash=payload.payload_hash if payload else None,
            started_at=start,
            attributes=attributes,
        )
    except ValueError as exc:
        raise IngestError(f"span {s['spanId']}: {exc}") from None

    return PreparedSpan(
        span=span,
        payload=payload,
        extra=extra,
        ended_at=end,
        repo_id=None if is_proxy else (str(service) if service else None),
        agent=None if is_proxy else (canonical.get(TELLTALE_AGENT) or service),
        session_source=session_source,
        endpoint_ref=endpoint_ref,
        unfitted=unfitted,
        frame=frame,
        is_proxy=is_proxy,
        raw_attrs={**merged_in, **canonical},
        redactions=redactions,
    )


def finalize_event_type(prepared: PreparedSpan, endpoint: EndpointRecord | None) -> None:
    """Event type per DECISIONS.md M03-Q2 (manifest kind first)."""
    event = derive_event_type(
        prepared.raw_attrs,
        endpoint.kind if endpoint else None,
        endpoint.position if endpoint else None,
    )
    prepared.span = prepared.span.model_copy(update={"event_type": event})
