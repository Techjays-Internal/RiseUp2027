"""Export-time span transform: normalise, tag, redact, truncate.

Runs on the export worker thread for every span, before any byte leaves the process:

1. Normalise instrumentor attributes onto ``core.schema`` names (``core.normalize``, the
   table shared with M03 ingest) and derive ``telltale.event.type``.
2. Optionally drop content (``sdk.capture_content: false``).
3. Redact every string attribute, event attribute and status message with
   ``core.patterns.redact``; record ``telltale.redactions`` as JSON ``[{type, field, hash}]``.
4. Truncate strings above the payload limit (UTF-8 bytes) and set ``telltale.truncated``.
5. Replace invalid UTF-8 (lone surrogates) so encoding never fails.
"""

from __future__ import annotations

import contextlib
import json
import re
from collections.abc import Callable, Mapping
from typing import Any

from opentelemetry.sdk.trace import Event, ReadableSpan
from opentelemetry.trace import Status

from telltale_core.normalize import derive_event_type, normalize_attributes
from telltale_core.patterns import PLACEHOLDER_RE, redact
from telltale_core.schema import (
    TELLTALE_CAPTURE_LAYER,
    TELLTALE_DROPPED_SPANS,
    TELLTALE_ENDPOINT_ID,
    TELLTALE_EVENT_TYPE,
    TELLTALE_INPUT,
    TELLTALE_OUTPUT,
    TELLTALE_REDACTIONS,
    TELLTALE_REPO_COMMIT,
    TELLTALE_TRUNCATED,
    TELLTALE_UNFITTED_FRAME,
    UNFITTED,
)

# Longest secret pattern (PEM) is ~8 KB: scan this much past the cut so no secret straddles it.
_REDACT_MARGIN = 9 * 1024

_CONTENT_KEY_RE = re.compile(
    r"^(input\.value|output\.value|llm\.(input|output)_messages\..*|llm\.prompts.*|"
    r"gen_ai\.(prompt|completion)\..*|gen_ai\.(input|output)\.messages|"
    r"traceloop\.entity\.(input|output)|telltale\.(input|output))$"
)

FIELD_NAMES = {TELLTALE_INPUT: "input", TELLTALE_OUTPUT: "output"}


def _field(key: str) -> str:
    return FIELD_NAMES.get(key, key)


def utf8_safe(s: str) -> str:
    try:
        s.encode("utf-8")
        return s
    except UnicodeEncodeError:
        return s.encode("utf-8", "backslashreplace").decode("utf-8")


def truncate_utf8(s: str, max_bytes: int) -> tuple[str, bool]:
    """Cut ``s`` to at most ``max_bytes`` UTF-8 bytes, never inside a redaction placeholder."""
    if len(s) * 4 <= max_bytes:  # fast path: can't exceed
        return s, False
    data = s.encode("utf-8")
    if len(data) <= max_bytes:
        return s, False
    cut = data[:max_bytes].decode("utf-8", "ignore")
    # don't leave half a placeholder at the end
    tail = cut.rfind("[SECRET:")
    if tail != -1 and not PLACEHOLDER_RE.match(cut, tail):
        cut = cut[:tail]
    return cut, True


class Redactor:
    """Redacts and truncates strings, collecting redaction records."""

    def __init__(self, max_bytes: int) -> None:
        self.max_bytes = max_bytes
        self.records: list[dict[str, str]] = []
        self.truncated = False

    def text(self, key: str, value: str) -> str:
        value = utf8_safe(value)
        # pre-cut huge strings (chars >= bytes/4) keeping a margin so cuts can't split a secret
        limit_chars = self.max_bytes + _REDACT_MARGIN
        if len(value) > limit_chars:
            value = value[:limit_chars]
            self.truncated = True
        result = redact(value)
        for m in result.matches:
            self.records.append({"type": m.type, "field": _field(key), "hash": m.hash8})
        out, cut = truncate_utf8(result.text, self.max_bytes)
        if cut:
            self.truncated = True
        return out

    def value(self, key: str, value: Any) -> Any:
        if isinstance(value, str):
            return self.text(key, value)
        if isinstance(value, bytes):
            return self.text(key, value.decode("utf-8", "replace"))
        if isinstance(value, (list, tuple)):
            return tuple(self.value(key, v) for v in value)
        return value


def build_transform(
    *,
    max_bytes: int,
    capture_content: bool,
    commit: str | None,
    layer_for_scope: Callable[[str], str | None],
    endpoint_kind: Callable[[str], tuple[str | None, str | None]],
) -> Callable[[ReadableSpan, int], ReadableSpan]:
    """Return the export transform. ``endpoint_kind(id)`` → (kind, position) from the manifest."""

    def transform(span: ReadableSpan, dropped: int) -> ReadableSpan:
        raw: Mapping[str, Any] = span.attributes or {}
        scope = span.instrumentation_scope.name if span.instrumentation_scope else ""
        canonical, extra = normalize_attributes(raw)
        attrs: dict[str, Any] = {**extra, **canonical}

        layer = attrs.get(TELLTALE_CAPTURE_LAYER) or layer_for_scope(scope)
        if layer:
            attrs[TELLTALE_CAPTURE_LAYER] = layer
            if TELLTALE_EVENT_TYPE not in attrs:
                kind, position = endpoint_kind(str(attrs.get(TELLTALE_ENDPOINT_ID, "")))
                attrs[TELLTALE_EVENT_TYPE] = derive_event_type(raw, kind, position).value
            # Framework structure (graph / node / chain spans) is not a pipe: don't report it
            # as an unfitted endpoint. Matched endpoints and L1/L3 spans are kept as tagged.
            if (
                layer == "L2"
                and attrs.get(TELLTALE_EVENT_TYPE) == "handoff"
                and attrs.get(TELLTALE_ENDPOINT_ID) == UNFITTED
            ):
                attrs.pop(TELLTALE_ENDPOINT_ID, None)
                attrs.pop(TELLTALE_UNFITTED_FRAME, None)
        if commit and TELLTALE_REPO_COMMIT not in attrs:
            attrs[TELLTALE_REPO_COMMIT] = commit
        attrs[TELLTALE_DROPPED_SPANS] = dropped

        if not capture_content:
            for key in [k for k in attrs if _CONTENT_KEY_RE.match(k)]:
                del attrs[key]

        red = Redactor(max_bytes)
        attrs = {k: red.value(k, v) for k, v in attrs.items()}
        events = [
            Event(
                name=e.name,
                attributes={k: red.value(k, v) for k, v in (e.attributes or {}).items()},
                timestamp=e.timestamp,
            )
            for e in span.events
        ]
        status = span.status
        if status.description:
            status = Status(status.status_code, red.text("status", status.description))
        if red.records:
            prior = raw.get(TELLTALE_REDACTIONS)
            records = red.records
            if isinstance(prior, str):
                with contextlib.suppress(ValueError):
                    records = json.loads(prior) + records
            attrs[TELLTALE_REDACTIONS] = json.dumps(records, separators=(",", ":"))
        if red.truncated:
            attrs[TELLTALE_TRUNCATED] = True

        return ReadableSpan(
            name=red.text("name", span.name),
            context=span.context,
            parent=span.parent,
            resource=span.resource,
            attributes=attrs,
            events=events,
            links=span.links,
            kind=span.kind,
            status=status,
            start_time=span.start_time,
            end_time=span.end_time,
            instrumentation_scope=span.instrumentation_scope,
        )

    return transform
