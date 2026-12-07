"""Build ``SensorContext`` objects from fixture files, without storage.

- OTLP/HTTP JSON (``fixtures/otlp/*.json``): attributes decoded and normalised with
  ``telltale_core.normalize`` (the same table the SDK and ingest use); content moves from
  ``telltale.input``/``telltale.output`` into a ``PayloadRecord``.
- Claude Code hook payloads (a JSON list, e.g. ``claude_code_hooks.json``): a light stand-in
  for M03's ``/ingest/hook`` mapping, enough to run sensors on them: ``UserPromptSubmit`` →
  ``user_input``; ``PreToolUse`` → the tool's event type (Bash → shell, ...); ``PostToolUse`` →
  ``tool_result``; other hook events are skipped. Endpoint names are ``claude-code › <tool>``.

Spans are ordered by start time per session; each context's ``recent_spans`` holds the
session's previous spans (up to 50).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from telltale_core.manifest import Manifest
from telltale_core.models import EndpointRecord, PayloadRecord, SensorContext, SpanRecord
from telltale_core.normalize import (
    derive_event_type,
    event_type_for_tool,
    normalize_attributes,
    otlp_attributes,
)
from telltale_core.schema import (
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
    TELLTALE_INPUT,
    TELLTALE_LOOP_STEP,
    TELLTALE_OUTPUT,
    TELLTALE_REPO_COMMIT,
    TELLTALE_USAGE_CACHE_READ,
    TELLTALE_USAGE_CACHE_WRITE,
    TELLTALE_WORKSPACE,
    UNFITTED,
    CaptureLayer,
    EventType,
)

WINDOW = 50
HOOK_AGENT = "claude-code"
_HOOK_BASE = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)


@dataclass
class FixtureRun:
    """Contexts built from one fixture file, in processing order."""

    path: Path
    format: str  # "otlp" | "claude_code_hooks"
    contexts: list[SensorContext]

    @property
    def sessions(self) -> set[str]:
        return {c.span.session_id for c in self.contexts}


def load_fixture(path: str | Path, manifest: Manifest | None = None) -> FixtureRun:
    p = Path(path)
    doc = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(doc, list):
        spans = list(_hook_spans(doc))
        fmt = "claude_code_hooks"
    elif isinstance(doc, dict) and "resourceSpans" in doc:
        spans = list(_otlp_spans(doc))
        fmt = "otlp"
    else:
        raise ValueError(f"{p}: not an OTLP JSON document or a list of hook payloads")
    return FixtureRun(p, fmt, list(build_contexts(spans, manifest)))


def build_contexts(
    spans: Iterable[tuple[SpanRecord, PayloadRecord | None]], manifest: Manifest | None = None
) -> Iterator[SensorContext]:
    """Order spans per session by start time and attach session windows and endpoints."""
    items = sorted(spans, key=lambda sp: (sp[0].started_at, sp[0].span_id))
    history: dict[str, list[SpanRecord]] = {}
    workspace: dict[str, str] = {}
    for span, payload in items:
        prior = history.setdefault(span.session_id, [])
        ws = span.attributes.get(TELLTALE_WORKSPACE)
        if ws:
            workspace.setdefault(span.session_id, str(ws))
        yield SensorContext(
            span=span,
            payload=payload,
            recent_spans=list(prior[-WINDOW:]),
            endpoint=_endpoint(span, manifest),
            workspace_root=workspace.get(span.session_id),
        )
        prior.append(span)


def _endpoint(span: SpanRecord, manifest: Manifest | None) -> EndpointRecord | None:
    if manifest is None or not span.endpoint_id:
        return None
    ep = manifest.endpoint(span.endpoint_id)
    if ep is None:
        return None
    return EndpointRecord(
        endpoint_id=ep.id,
        repo_id=manifest.repo,
        name=ep.name,
        description=ep.description,
        position=ep.position,
        kind=ep.kind,
        file=ep.location.file if ep.location else None,
        symbol=ep.location.symbol if ep.location else None,
        layer=ep.layer,
        data_categories=list(ep.data_categories),
        sensor_profile=list(ep.sensors),
        name_source=ep.name_source,
        name_locked=ep.name_locked,
        status=ep.status,
    )


# --- OTLP ---------------------------------------------------------------------------------


def _otlp_spans(doc: dict[str, Any]) -> Iterator[tuple[SpanRecord, PayloadRecord | None]]:
    for rs in doc.get("resourceSpans", []):
        resource = otlp_attributes(rs.get("resource", {}).get("attributes", []))
        for ss in rs.get("scopeSpans", []):
            for raw in ss.get("spans", []):
                yield _otlp_span(raw, resource)


def _otlp_span(
    raw: dict[str, Any], resource: dict[str, Any]
) -> tuple[SpanRecord, PayloadRecord | None]:
    attrs = otlp_attributes(raw.get("attributes", []))
    canonical, extra = normalize_attributes(attrs)
    event_type = derive_event_type({**attrs, **canonical})
    text_in = canonical.pop(TELLTALE_INPUT, None)
    text_out = canonical.pop(TELLTALE_OUTPUT, None)
    payload = _payload(text_in, text_out)
    endpoint = canonical.get(TELLTALE_ENDPOINT_ID)
    session = canonical.get(GEN_AI_CONVERSATION_ID) or raw["traceId"]
    extra.pop("input.value", None)
    extra.pop("output.value", None)
    attributes = {**extra, **canonical}
    if resource.get(SERVICE_NAME):
        attributes.setdefault(SERVICE_NAME, resource[SERVICE_NAME])
    if resource.get(TELLTALE_REPO_COMMIT):
        attributes.setdefault(TELLTALE_REPO_COMMIT, resource[TELLTALE_REPO_COMMIT])
    layer = canonical.get(TELLTALE_CAPTURE_LAYER)
    span = SpanRecord(
        span_id=raw["spanId"],
        trace_id=raw["traceId"],
        parent_span_id=raw.get("parentSpanId") or None,
        session_id=str(session),
        endpoint_id=None if not endpoint or endpoint == UNFITTED else str(endpoint),
        event_type=event_type,
        name=raw.get("name"),
        provider=canonical.get(GEN_AI_PROVIDER_NAME),
        model=canonical.get(GEN_AI_RESPONSE_MODEL) or canonical.get(GEN_AI_REQUEST_MODEL),
        tool_name=canonical.get(GEN_AI_TOOL_NAME),
        capture_layer=CaptureLayer(layer) if layer in CaptureLayer.__members__ else None,
        input_tokens=canonical.get(GEN_AI_USAGE_INPUT_TOKENS),
        output_tokens=canonical.get(GEN_AI_USAGE_OUTPUT_TOKENS),
        cache_read=canonical.get(TELLTALE_USAGE_CACHE_READ),
        cache_write=canonical.get(TELLTALE_USAGE_CACHE_WRITE),
        latency_ms=_latency(raw),
        status="error" if raw.get("status", {}).get("code") == 2 else "ok",
        loop_step=_int(canonical.get(TELLTALE_LOOP_STEP)),
        commit_sha=attributes.get(TELLTALE_REPO_COMMIT),
        payload_hash=payload.payload_hash if payload else None,
        started_at=_nanos(raw.get("startTimeUnixNano")),
        attributes=attributes,
    )
    return span, payload


def _payload(text_in: Any, text_out: Any) -> PayloadRecord | None:
    if text_in is None and text_out is None:
        return None
    tin = text_in if isinstance(text_in, str) or text_in is None else json.dumps(text_in)
    tout = text_out if isinstance(text_out, str) or text_out is None else json.dumps(text_out)
    digest = hashlib.sha256(f"{tin}\x00{tout}".encode("utf-8", "surrogatepass")).hexdigest()
    return PayloadRecord(
        payload_hash=f"ph_{digest[:12]}",
        input_redacted=tin,
        output_redacted=tout,
        size_bytes=len((tin or "").encode()) + len((tout or "").encode()),
    )


def _nanos(value: Any) -> datetime:
    try:
        ns = int(value)
    except (TypeError, ValueError):
        return _HOOK_BASE
    return datetime.fromtimestamp(ns / 1e9, tz=UTC)


def _latency(raw: dict[str, Any]) -> float | None:
    try:
        return max(0.0, (int(raw["endTimeUnixNano"]) - int(raw["startTimeUnixNano"])) / 1e6)
    except (KeyError, TypeError, ValueError):
        return None


def _int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


# --- Claude Code hooks --------------------------------------------------------------------


def _hook_spans(
    payloads: list[dict[str, Any]],
) -> Iterator[tuple[SpanRecord, PayloadRecord | None]]:
    for i, hook in enumerate(payloads):
        event = hook.get("hook_event_name")
        session = str(hook.get("session_id") or "unknown")
        tool = hook.get("tool_name")
        if event == "UserPromptSubmit":
            event_type, text_in, text_out = EventType.USER_INPUT, hook.get("prompt"), None
        elif event == "PreToolUse":
            event_type = event_type_for_tool(tool)
            text_in, text_out = _as_text(hook.get("tool_input")), None
        elif event == "PostToolUse":
            event_type = EventType.TOOL_RESULT
            text_in, text_out = None, _as_text(hook.get("tool_response"))
        else:
            continue
        span_id = hashlib.sha256(f"{session}|{i}|{event}".encode()).hexdigest()[:16]
        trace_id = hashlib.sha256(f"{session}|trace".encode()).hexdigest()[:32]
        payload = _payload(text_in, text_out)
        attributes: dict[str, Any] = {
            TELLTALE_AGENT: HOOK_AGENT,
            SERVICE_NAME: HOOK_AGENT,
            TELLTALE_CAPTURE_LAYER: "L4",
            "claude_code.hook_event": event,
        }
        if hook.get("cwd"):
            attributes["cwd"] = hook["cwd"]
        if hook.get("tool_use_id"):
            attributes["gen_ai.tool.call.id"] = hook["tool_use_id"]
        yield (
            SpanRecord(
                span_id=span_id,
                trace_id=trace_id,
                session_id=session,
                event_type=event_type,
                name=f"{event} {tool}" if tool else str(event),
                tool_name=tool,
                capture_layer=CaptureLayer.L4,
                payload_hash=payload.payload_hash if payload else None,
                started_at=_HOOK_BASE + timedelta(seconds=i),
                attributes=attributes,
            ),
            payload,
        )


def _as_text(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def run_fixture(path: str | Path, engine: Any = None, manifest: Manifest | None = None):
    """Load a fixture, run every context through an engine, return (run, ranked findings)."""
    from telltale_sensors.engine import Engine

    run = load_fixture(path, manifest)
    eng = engine if engine is not None else Engine(manifest=manifest)
    try:
        eng.process_many(run.contexts)
        return run, eng.findings()
    finally:
        if engine is None:
            eng.close()
