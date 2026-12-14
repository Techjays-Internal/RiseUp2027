"""Turn what the mock collector stored (raw OTLP/HTTP bodies) into one OTLP JSON document,
the format ``telltale_sensors.fixtures`` reads, plus a flat span list for checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from google.protobuf.json_format import MessageToDict
from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import ExportTraceServiceRequest

from telltale_core.normalize import otlp_attributes


def _b64_to_hex(value: str) -> str:
    import base64

    try:
        return base64.b64decode(value).hex()
    except (ValueError, TypeError):
        return value


def load_collected(folder: Path) -> dict[str, Any]:
    """Merge every stored export under ``folder`` (``*.pb`` protobuf or ``*.json``)."""
    resource_spans: list[dict[str, Any]] = []
    for f in sorted(folder.glob("*")):
        if f.suffix == ".pb":
            req = ExportTraceServiceRequest()
            req.ParseFromString(f.read_bytes())
            doc = MessageToDict(req)
            for rs in doc.get("resourceSpans", []):
                for ss in rs.get("scopeSpans", []):
                    for sp in ss.get("spans", []):
                        for k in ("traceId", "spanId", "parentSpanId"):
                            if sp.get(k):
                                sp[k] = _b64_to_hex(sp[k])
        elif f.suffix == ".json":
            doc = json.loads(f.read_text(encoding="utf-8"))
        else:
            continue
        resource_spans.extend(doc.get("resourceSpans", []))
    return {"resourceSpans": resource_spans}


def flat_spans(doc: dict[str, Any]) -> list[dict[str, Any]]:
    """``[{name, service, attributes, start, trace_id, span_id}]`` sorted by start time."""
    out = []
    for rs in doc.get("resourceSpans", []):
        res = otlp_attributes(rs.get("resource", {}).get("attributes", []))
        for ss in rs.get("scopeSpans", []):
            for sp in ss.get("spans", []):
                out.append(
                    {
                        "name": sp.get("name", ""),
                        "service": res.get("service.name"),
                        "scope": ss.get("scope", {}).get("name"),
                        "attributes": otlp_attributes(sp.get("attributes", [])),
                        "start": int(sp.get("startTimeUnixNano", 0)),
                        "trace_id": sp.get("traceId"),
                        "span_id": sp.get("spanId"),
                    }
                )
    out.sort(key=lambda s: s["start"])
    return out
