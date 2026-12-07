"""Shared test helpers for sensor tests: build SensorContexts without storage."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from telltale_core.models import EndpointRecord, PayloadRecord, SensorContext, SpanRecord
from telltale_core.schema import EventType

BASE = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)


class CtxFactory:
    """Builds spans and contexts; keeps a per-session history so recent_spans is realistic."""

    def __init__(self) -> None:
        self._n = 0
        self._history: dict[str, list[SpanRecord]] = {}

    def span(
        self,
        event_type: EventType | str = EventType.TOOL_CALL,
        *,
        session: str = "s1",
        span_id: str | None = None,
        tool: str | None = None,
        step: int | None = None,
        endpoint_id: str | None = None,
        attrs: dict[str, Any] | None = None,
        tokens: dict[str, int] | None = None,
        payload_hash: str | None = None,
    ) -> SpanRecord:
        self._n += 1
        tokens = tokens or {}
        return SpanRecord(
            span_id=span_id or hashlib.sha256(f"span{self._n}".encode()).hexdigest()[:16],
            trace_id="0" * 31 + "1",
            session_id=session,
            endpoint_id=endpoint_id,
            event_type=EventType(event_type),
            tool_name=tool,
            loop_step=step,
            input_tokens=tokens.get("input"),
            output_tokens=tokens.get("output"),
            cache_read=tokens.get("cache_read"),
            cache_write=tokens.get("cache_write"),
            payload_hash=payload_hash,
            started_at=BASE + timedelta(seconds=self._n),
            attributes=attrs or {},
        )

    def ctx(
        self,
        event_type: EventType | str = EventType.TOOL_CALL,
        *,
        input: str | None = None,
        output: str | None = None,
        endpoint: EndpointRecord | None = None,
        workspace: str | None = None,
        record: bool = True,
        **span_kw: Any,
    ) -> SensorContext:
        if endpoint is not None and "endpoint_id" not in span_kw:
            span_kw["endpoint_id"] = endpoint.endpoint_id
        payload = None
        if input is not None or output is not None:
            h = hashlib.sha256(f"{input}|{output}".encode()).hexdigest()[:12]
            payload = PayloadRecord(
                payload_hash=f"ph_{h}", input_redacted=input, output_redacted=output
            )
            span_kw.setdefault("payload_hash", payload.payload_hash)
        span = self.span(event_type, **span_kw)
        history = self._history.setdefault(span.session_id, [])
        ctx = SensorContext(
            span=span,
            payload=payload,
            recent_spans=list(history[-50:]),
            endpoint=endpoint,
            workspace_root=workspace,
        )
        if record:
            history.append(span)
        return ctx


def endpoint(
    kind: str = "tool",
    *,
    position: str = "outlet",
    name: str = "agent › tool",
    endpoint_id: str = "ep_00aa01",
    profile: list[str] | None = None,
) -> EndpointRecord:
    return EndpointRecord(
        endpoint_id=endpoint_id,
        repo_id="agent",
        name=name,
        position=position,
        kind=kind,
        sensor_profile=profile or [],
    )


@pytest.fixture
def factory() -> CtxFactory:
    return CtxFactory()


@pytest.fixture
def make_endpoint():
    return endpoint
