"""Ingest pipeline: decode -> normalise -> resolve endpoints -> store -> match -> enqueue.

``IngestService`` is used by the HTTP routes (``router.py``) and directly by tools such as
the module demo. Writes for one request run in one storage transaction, so a request is
stored completely or not at all; span IDs make re-delivery idempotent. Span IDs are put on
the sensor queue only after commit; when the queue is full they are marked
``sensing_pending`` for the sweeper.
"""

from __future__ import annotations

import asyncio
import posixpath
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import structlog

from telltale_core.config import Settings, load_config
from telltale_core.schema import EventType
from telltale_server.ingest.hooks import SESSION_SOURCE, PreparedHook, prepare_hook
from telltale_server.ingest.matching import reconcile
from telltale_server.ingest.normalize import PreparedSpan, finalize_event_type, prepare_otlp_span
from telltale_server.ingest.otlp import IngestError, decode_request
from telltale_server.storage.duckdb_store import DuckDBStorage
from telltale_server.storage.prices import PriceTable
from telltale_server.storage.queue import QueueBackend
from telltale_server.storage.retention import payload_expiry

log = structlog.get_logger(__name__)


@dataclass(frozen=True)
class UnfittedDetected:
    """Internal event for M08's targeted scan: a new unfitted pipe was seen."""

    event_id: str
    kind: str  # frame | span | bypass
    repo_id: str | None
    session_id: str | None
    model: str | None
    frame: dict[str, Any] | None
    span_id: str | None


@dataclass
class IngestResult:
    accepted: int = 0
    duplicates: int = 0
    span_ids: list[str] = field(default_factory=list)
    unfitted_events: list[UnfittedDetected] = field(default_factory=list)
    redactions: int = 0
    warnings: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "accepted": self.accepted,
            "duplicates": self.duplicates,
            "span_ids": self.span_ids,
            "warnings": self.warnings,
        }


Listener = Callable[[UnfittedDetected], None]


class IngestService:
    def __init__(
        self,
        storage: DuckDBStorage,
        queue: QueueBackend | None = None,
        settings: Settings | None = None,
        prices: PriceTable | None = None,
    ):
        self.storage = storage
        self.queue = queue
        self.settings = settings or load_config()
        self.prices = prices or PriceTable.load(self.settings.ingest.prices_overrides)
        self._listeners: list[Listener] = []

    # --- events ---------------------------------------------------------------------------

    def subscribe(self, listener: Listener) -> None:
        """Get ``UnfittedDetected`` events (M08 targeted scans)."""
        self._listeners.append(listener)

    def _emit(self, events: Iterable[UnfittedDetected]) -> None:
        for ev in events:
            log.info("ingest.unfitted_detected", event_id=ev.event_id, kind=ev.kind)
            for listener in self._listeners:
                try:
                    listener(ev)
                except Exception as exc:  # a listener must never break ingest
                    log.warning("ingest.listener_failed", error=str(exc))

    # --- OTLP -----------------------------------------------------------------------------

    def _expiry(self) -> datetime:
        return payload_expiry(self.settings.retention.payload_days)

    def ingest_otlp_sync(
        self, body: bytes, content_type: str | None, content_encoding: str | None = None
    ) -> IngestResult:
        """Decode, validate and store one OTLP request (no queueing)."""
        raws = decode_request(body, content_type, content_encoding)
        expires = self._expiry()
        prepared = [prepare_otlp_span(r, expires_at=expires) for r in raws]
        return self._store(prepared)

    async def ingest_otlp(
        self, body: bytes, content_type: str | None, content_encoding: str | None = None
    ) -> IngestResult:
        result = await asyncio.to_thread(
            self.ingest_otlp_sync, body, content_type, content_encoding
        )
        await self.enqueue(result.span_ids)
        return result

    # --- hooks ----------------------------------------------------------------------------

    def ingest_hooks_sync(self, payloads: list[Any]) -> IngestResult:
        """Validate all payloads first (any invalid -> IngestError, nothing written)."""
        expires = self._expiry()
        hooks = [prepare_hook(p, expires_at=expires) for p in payloads]
        return self._store_hooks(hooks)

    async def ingest_hooks(self, payloads: list[Any]) -> IngestResult:
        result = await asyncio.to_thread(self.ingest_hooks_sync, payloads)
        await self.enqueue(result.span_ids)
        return result

    def _store_hooks(self, hooks: list[PreparedHook]) -> IngestResult:
        result = IngestResult()
        spans = [h.span for h in hooks if h.span is not None]
        with self.storage.transaction():
            for h in hooks:
                repo = posixpath.basename(h.cwd.rstrip("/")) if h.cwd else None
                self.storage.ensure_session(
                    h.session_id,
                    source=SESSION_SOURCE,
                    started_at=h.received_at,
                    ended_at=h.received_at if h.ended else None,
                    repo_id=repo,
                    agent="claude-code",
                )
                if h.endpoint is not None:
                    self.storage.insert_endpoint_if_absent(h.endpoint)
                if h.reported_cost is not None:
                    self.storage.set_session_reported_cost(h.session_id, h.reported_cost)
                if h.extra is not None and h.extra_id:
                    self.storage.insert_extra(
                        source="claude_code_hook",
                        kind=h.event,
                        session_id=h.session_id,
                        payload=h.extra,
                        extra_id=h.extra_id,
                    )
                if not h.known:
                    msg = f"unknown hook event '{h.event}' stored as extra"
                    result.warnings.append(msg)
                    log.warning("ingest.unknown_hook_event", hook_event=h.event)
            inner = self._store(spans, emit=False)
            self.storage.refresh_session_rollups({h.session_id for h in hooks})
        result.accepted, result.duplicates = inner.accepted, inner.duplicates
        result.span_ids = inner.span_ids
        result.unfitted_events = inner.unfitted_events
        self._emit(inner.unfitted_events)  # after commit
        return result

    # --- shared store path ----------------------------------------------------------------

    def _store(self, prepared: list[PreparedSpan], *, emit: bool = True) -> IngestResult:
        result = IngestResult()
        # Duplicates inside one request: keep the first.
        unique: dict[str, PreparedSpan] = {}
        for p in prepared:
            if p.span.span_id in unique:
                result.duplicates += 1
            else:
                unique[p.span.span_id] = p
        refs = {p.endpoint_ref for p in unique.values() if p.endpoint_ref and not p.unfitted}
        new_events: list[UnfittedDetected] = []

        with self.storage.transaction():
            endpoints = self.storage.get_endpoints(refs)
            for p in unique.values():
                ep = endpoints.get(p.endpoint_ref or "")
                if not p.event_type_final:
                    finalize_event_type(p, ep)
                p.unknown_endpoint = bool(p.endpoint_ref and not p.unfitted and ep is None)
                if p.span.event_type is EventType.LLM_CALL:
                    s = p.span
                    p.cost_usd = self.prices.cost(
                        s.model,
                        s.provider,
                        input_tokens=s.input_tokens,
                        output_tokens=s.output_tokens,
                        cache_read=s.cache_read,
                        cache_write=s.cache_write,
                    )
                result.redactions += p.redactions

            # Sessions first (min start / max end per batch).
            sessions: dict[str, dict[str, Any]] = {}
            for p in unique.values():
                s = sessions.setdefault(
                    p.span.session_id,
                    {
                        "source": p.session_source,
                        "start": p.span.started_at,
                        "end": p.ended_at,
                        "repo": p.repo_id,
                        "agent": p.agent,
                    },
                )
                s["start"] = min(s["start"], p.span.started_at)
                if p.ended_at:
                    s["end"] = max(s["end"] or p.ended_at, p.ended_at)
                s["repo"] = s["repo"] or p.repo_id
                s["agent"] = s["agent"] or p.agent
                if s["source"] in ("otlp", "trace_id") and p.session_source not in (
                    "otlp",
                    "trace_id",
                ):
                    s["source"] = p.session_source
            for sid, s in sessions.items():
                self.storage.ensure_session(
                    sid,
                    source=s["source"],
                    started_at=s["start"],
                    ended_at=s["end"],
                    repo_id=s["repo"],
                    agent=s["agent"],
                )

            inserted: list[PreparedSpan] = []
            for p in unique.values():
                ok = self.storage.insert_span(
                    p.span,
                    extra=p.extra,
                    repo_id=p.repo_id,
                    cost_usd=p.cost_usd,
                    ended_at=p.ended_at,
                    unknown_endpoint=p.unknown_endpoint,
                )
                if not ok:
                    result.duplicates += 1
                    continue
                if p.payload is not None:
                    self.storage.upsert_payload(p.payload)
                inserted.append(p)

            calls = Counter(
                p.endpoint_ref
                for p in inserted
                if p.endpoint_ref and not p.unfitted and not p.unknown_endpoint
            )
            if calls:
                self.storage.record_endpoint_calls(calls)

            for p in inserted:
                if p.unfitted and p.span.event_type is not EventType.HANDOFF:
                    new_events += self._unfitted(p)

            touched = {p.span.session_id for p in inserted}
            llm = [p for p in inserted if p.span.event_type is EventType.LLM_CALL]
            if llm:
                changes, matched_sessions = reconcile(
                    self.storage,
                    {p.span.session_id for p in llm},
                    {p.span.trace_id for p in llm},
                    window_s=self.settings.ingest.match_window_s,
                    coverage_window_s=self.settings.ingest.coverage_window_s,
                )
                for c in changes:
                    if c.created:
                        new_events.append(
                            UnfittedDetected(
                                c.event_id, "bypass", c.repo_id, None, c.model, None, None
                            )
                        )
                touched |= matched_sessions
            self.storage.refresh_session_rollups(touched)

        result.accepted = len(inserted)
        result.span_ids = [p.span.span_id for p in inserted]
        result.unfitted_events = new_events
        if result.redactions:
            log.warning("ingest.redacted_on_arrival", secrets=result.redactions)
        if emit:
            self._emit(new_events)
        return result

    def _unfitted(self, p: PreparedSpan) -> list[UnfittedDetected]:
        repo = p.repo_id or "unknown"
        frame = p.frame if p.frame and p.frame.get("file") else None
        if frame:
            kind = "frame"
            key = f"frame|{repo}|{frame.get('file')}|{frame.get('function')}"
        else:
            kind = "span"
            key = f"span|{repo}|{p.span.event_type.value}|{p.span.model or p.span.name}"
        event_id, created = self.storage.bump_unfitted_event(
            event_key=key,
            kind=kind,
            span_id=p.span.span_id,
            seen_at=p.span.started_at,
            repo_id=p.repo_id,
            session_id=p.span.session_id,
            model=p.span.model,
            frame=frame,
        )
        if not created:
            return []
        return [
            UnfittedDetected(
                event_id, kind, p.repo_id, p.span.session_id, p.span.model, frame, p.span.span_id
            )
        ]

    # --- queue ----------------------------------------------------------------------------

    async def enqueue(self, span_ids: list[str]) -> int:
        """Put committed span IDs on the sensor queue; overflow is marked sensing_pending."""
        if self.queue is None or not span_ids:
            return 0
        for i, span_id in enumerate(span_ids):
            if not await self.queue.put(span_id):
                rest = span_ids[i:]
                await asyncio.to_thread(self.storage.mark_sensing_pending, rest)
                log.warning("queue.full", pending=len(rest))
                return i
        return len(span_ids)


__all__ = ["IngestError", "IngestResult", "IngestService", "UnfittedDetected"]
