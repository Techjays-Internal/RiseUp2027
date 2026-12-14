"""Start-time span processors: session resolver, then endpoint tagger (LLD "Module SDK").

Redaction is the third stage and runs at export time (``_redact``), so the host thread only
pays for two context-variable reads and a cached stack walk per span.
"""

from __future__ import annotations

from collections.abc import Callable

from opentelemetry.context import Context
from opentelemetry.sdk.trace import ReadableSpan, Span, SpanProcessor

from telltale import _dedup, _session, _state
from telltale._endpoint import EndpointTagger, frame_json
from telltale._log import log_once
from telltale_core.schema import (
    GEN_AI_CONVERSATION_ID,
    TELLTALE_ENDPOINT_ID,
    TELLTALE_SESSION_SOURCE,
    TELLTALE_UNFITTED_FRAME,
    UNFITTED,
)


class SessionProcessor(SpanProcessor):
    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        if not _state.active:
            return
        try:
            sid, source = _session.current()
            span.set_attribute(GEN_AI_CONVERSATION_ID, sid)
            span.set_attribute(TELLTALE_SESSION_SOURCE, source)
        except Exception as exc:
            log_once("warning", "session-proc", "telltale session resolver failed", error=repr(exc))

    def on_end(self, span: ReadableSpan) -> None:
        return None


class DedupProcessor(SpanProcessor):
    """Marks L1 spans started inside a framework model call (see ``_dedup``)."""

    def __init__(self, layer_for_scope: Callable[[str], str | None]) -> None:
        self.layer_for_scope = layer_for_scope

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        if not _state.active or not _dedup.in_framework_llm.get():
            return
        try:
            scope = span.instrumentation_scope.name if span.instrumentation_scope else ""
            if self.layer_for_scope(scope) == "L1":
                span.set_attribute(_dedup.SUPPRESS_ATTR, True)
        except Exception:
            pass

    def on_end(self, span: ReadableSpan) -> None:
        return None


class EndpointProcessor(SpanProcessor):
    def __init__(self, tagger: EndpointTagger) -> None:
        self.tagger = tagger

    def on_start(self, span: Span, parent_context: Context | None = None) -> None:
        if not _state.active:
            return
        try:
            attrs = span.attributes or {}
            if attrs.get(TELLTALE_ENDPOINT_ID):
                return  # decorated / manual span: keeps its declared endpoint
            endpoint, frame = self.tagger.lookup()
            span.set_attribute(TELLTALE_ENDPOINT_ID, endpoint)
            if endpoint == UNFITTED and frame is not None:
                span.set_attribute(TELLTALE_UNFITTED_FRAME, frame_json(frame))
        except Exception as exc:
            log_once("warning", "endpoint-proc", "telltale endpoint tagger failed", error=repr(exc))

    def on_end(self, span: ReadableSpan) -> None:
        return None
