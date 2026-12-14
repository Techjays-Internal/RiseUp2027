"""Shared helpers for M03 ingest tests: OTLP builders, a fresh storage + service, client."""

from __future__ import annotations

import base64
import copy
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from telltale_core.config import load_config
from telltale_server.ingest import IngestService, create_ingest_router
from telltale_server.storage import AsyncioSpanQueue, DuckDBStorage

REPO = Path(__file__).resolve().parents[4]
FIXTURES = REPO / "fixtures" / "otlp"
T0 = 1796115600000000000  # 2026-12-01T09:00:00Z in ns


def attr(key: str, value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        v = {"boolValue": value}
    elif isinstance(value, int):
        v = {"intValue": str(value)}
    elif isinstance(value, float):
        v = {"doubleValue": value}
    else:
        v = {"stringValue": str(value)}
    return {"key": key, "value": v}


def otlp_span(
    span_id: str,
    attrs: dict[str, Any],
    *,
    trace_id: str = "a" * 32,
    start_s: float = 0.0,
    dur_s: float = 0.5,
    name: str = "span",
    parent: str = "",
) -> dict[str, Any]:
    start = T0 + int(start_s * 1e9)
    return {
        "traceId": trace_id,
        "spanId": span_id,
        "parentSpanId": parent,
        "name": name,
        "kind": 3,
        "startTimeUnixNano": str(start),
        "endTimeUnixNano": str(start + int(dur_s * 1e9)),
        "attributes": [attr(k, v) for k, v in attrs.items()],
        "status": {"code": 1},
    }


def otlp_doc(spans: list[dict[str, Any]], service: str = "agent") -> dict[str, Any]:
    return {
        "resourceSpans": [
            {
                "resource": {"attributes": [attr("service.name", service)]},
                "scopeSpans": [{"scope": {"name": "test"}, "spans": spans}],
            }
        ]
    }


def llm_attrs(session: str, *, model: str = "gpt-4o-mini", layer: str = "L1", **extra: Any):
    base = {
        "gen_ai.operation.name": "chat",
        "gen_ai.provider.name": "openai",
        "gen_ai.request.model": model,
        "gen_ai.usage.input_tokens": 100,
        "gen_ai.usage.output_tokens": 10,
        "gen_ai.conversation.id": session,
        "telltale.capture.layer": layer,
    }
    base.update(extra)
    return base


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def to_protobuf(doc: dict[str, Any]) -> bytes:
    """OTLP JSON (hex IDs) -> ExportTraceServiceRequest bytes."""
    from google.protobuf.json_format import ParseDict
    from opentelemetry.proto.collector.trace.v1.trace_service_pb2 import (
        ExportTraceServiceRequest,
    )

    d = copy.deepcopy(doc)
    for rs in d["resourceSpans"]:
        for ss in rs["scopeSpans"]:
            for sp in ss["spans"]:
                for key in ("traceId", "spanId", "parentSpanId"):
                    if sp.get(key):
                        sp[key] = base64.b64encode(bytes.fromhex(sp[key])).decode()
                    else:
                        sp.pop(key, None)
    return ParseDict(d, ExportTraceServiceRequest()).SerializeToString()


@pytest.fixture
def settings():
    return load_config()


@pytest.fixture
def storage(tmp_path):
    with DuckDBStorage(tmp_path / "ingest.duckdb") as s:
        yield s


@pytest.fixture
def service(storage, settings):
    return IngestService(storage, AsyncioSpanQueue(maxsize=10_000), settings)


@pytest.fixture
def client(service):
    app = FastAPI()
    app.include_router(create_ingest_router(service))
    with TestClient(app) as c:
        yield c


class Helpers:
    """Builders exposed to tests through the ``h`` fixture (conftest isn't importable)."""

    attr = staticmethod(attr)
    otlp_span = staticmethod(otlp_span)
    otlp_doc = staticmethod(otlp_doc)
    llm_attrs = staticmethod(llm_attrs)
    load_fixture = staticmethod(load_fixture)
    to_protobuf = staticmethod(to_protobuf)
    FIXTURES = FIXTURES
    T0 = T0


@pytest.fixture
def h() -> type[Helpers]:
    return Helpers
