"""Decode OTLP/HTTP trace requests (JSON and protobuf) into plain span dicts.

Both encodings end up in the OTLP JSON shape (camelCase keys, hex trace/span IDs) so the
normaliser has one input format. Any structural problem raises ``IngestError`` before
anything is written.
"""

from __future__ import annotations

import base64
import gzip
import json
import re
import zlib
from dataclasses import dataclass
from typing import Any

from telltale_core.normalize import otlp_attributes


class IngestError(ValueError):
    """Input rejected (HTTP 400). The message says why."""


class UnsupportedMediaType(IngestError):
    """Content type is neither OTLP JSON nor protobuf (HTTP 415)."""


JSON_TYPES = ("application/json",)
PROTOBUF_TYPES = ("application/x-protobuf", "application/protobuf", "application/octet-stream")
_HEX32 = re.compile(r"^[0-9a-f]{32}$")
_HEX16 = re.compile(r"^[0-9a-f]{16}$")


@dataclass(frozen=True)
class RawSpan:
    """One OTLP span with its resource and scope, attributes decoded to dicts."""

    resource: dict[str, Any]
    scope: dict[str, Any]
    span: dict[str, Any]
    attributes: dict[str, Any]
    index: int


def decompress(body: bytes, content_encoding: str | None) -> bytes:
    enc = (content_encoding or "").strip().lower()
    try:
        if enc == "gzip":
            return gzip.decompress(body)
        if enc == "deflate":
            return zlib.decompress(body)
    except (OSError, zlib.error, EOFError) as exc:
        raise IngestError(f"cannot decompress body ({enc}): {exc}") from None
    if enc not in ("", "identity"):
        raise IngestError(f"unsupported content-encoding: {enc}")
    return body


def decode_request(
    body: bytes, content_type: str | None, content_encoding: str | None = None
) -> list[RawSpan]:
    """Decode an ExportTraceServiceRequest body into ``RawSpan`` objects."""
    ctype = (content_type or "application/json").split(";")[0].strip().lower()
    data = decompress(body, content_encoding)
    if ctype in JSON_TYPES:
        try:
            doc = json.loads(data.decode("utf-8") if data else "{}")
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise IngestError(f"body is not valid JSON: {exc}") from None
    elif ctype in PROTOBUF_TYPES:
        doc = _protobuf_to_json(data)
    else:
        raise UnsupportedMediaType(
            f"unsupported content-type '{ctype}' (use application/json or application/x-protobuf)"
        )
    return parse_document(doc)


def _protobuf_to_json(data: bytes) -> dict[str, Any]:
    from google.protobuf.json_format import MessageToDict
    from google.protobuf.message import DecodeError
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    req = ExportTraceServiceRequest()
    try:
        req.ParseFromString(data)
    except DecodeError as exc:
        raise IngestError(f"body is not a valid OTLP protobuf request: {exc}") from None
    doc = MessageToDict(req, use_integers_for_enums=True)
    for rs in doc.get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            for span in ss.get("spans", []):
                for key in ("traceId", "spanId", "parentSpanId"):
                    if span.get(key):
                        span[key] = base64.b64decode(span[key]).hex()
    return doc


def _require(cond: bool, where: str, why: str) -> None:
    if not cond:
        raise IngestError(f"{where}: {why}")


def parse_document(doc: Any) -> list[RawSpan]:
    """Validate an OTLP JSON document and flatten it to spans."""
    _require(isinstance(doc, dict), "body", "expected a JSON object")
    resource_spans = doc.get("resourceSpans", [])
    _require(isinstance(resource_spans, list), "resourceSpans", "expected a list")
    out: list[RawSpan] = []
    for i, rs in enumerate(resource_spans):
        where = f"resourceSpans[{i}]"
        _require(isinstance(rs, dict), where, "expected an object")
        resource = _attrs(rs.get("resource", {}).get("attributes", []), f"{where}.resource")
        scope_spans = rs.get("scopeSpans", rs.get("instrumentationLibrarySpans", []))
        _require(isinstance(scope_spans, list), f"{where}.scopeSpans", "expected a list")
        for j, ss in enumerate(scope_spans):
            swhere = f"{where}.scopeSpans[{j}]"
            _require(isinstance(ss, dict), swhere, "expected an object")
            scope = ss.get("scope", ss.get("instrumentationLibrary", {})) or {}
            spans = ss.get("spans", [])
            _require(isinstance(spans, list), f"{swhere}.spans", "expected a list")
            for k, span in enumerate(spans):
                out.append(_check_span(span, f"{swhere}.spans[{k}]", resource, scope, len(out)))
    return out


def _attrs(items: Any, where: str) -> dict[str, Any]:
    _require(isinstance(items, list), f"{where}.attributes", "expected a list")
    for n, item in enumerate(items):
        _require(
            isinstance(item, dict) and isinstance(item.get("key"), str),
            f"{where}.attributes[{n}]",
            "expected {key, value}",
        )
    try:
        return otlp_attributes(items)
    except (TypeError, ValueError, KeyError, AttributeError) as exc:
        raise IngestError(f"{where}.attributes: bad value ({exc})") from None


def _check_span(
    span: Any, where: str, resource: dict[str, Any], scope: dict[str, Any], index: int
) -> RawSpan:
    _require(isinstance(span, dict), where, "expected an object")
    trace_id = str(span.get("traceId") or "").lower()
    span_id = str(span.get("spanId") or "").lower()
    _require(bool(_HEX32.match(trace_id)) and trace_id != "0" * 32, where, "bad traceId")
    _require(bool(_HEX16.match(span_id)) and span_id != "0" * 16, where, "bad spanId")
    parent = str(span.get("parentSpanId") or "").lower()
    _require(parent == "" or bool(_HEX16.match(parent)), where, "bad parentSpanId")
    try:
        start = int(span.get("startTimeUnixNano"))
        end = int(span.get("endTimeUnixNano") or start)
    except (TypeError, ValueError):
        raise IngestError(f"{where}: startTimeUnixNano missing or not an integer") from None
    _require(start > 0, where, "startTimeUnixNano must be positive")
    clean = dict(span)
    clean.update(
        traceId=trace_id,
        spanId=span_id,
        parentSpanId=parent,
        startTimeUnixNano=start,
        endTimeUnixNano=max(end, start),
    )
    attributes = _attrs(span.get("attributes", []), where)
    return RawSpan(resource, dict(scope), clean, attributes, index)
