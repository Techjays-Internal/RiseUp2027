"""In-process event bus for the SSE stream (M09-T04).

Every event gets a monotonic ``seq`` (the SSE ``id:``), is kept in a bounded history for
``Last-Event-ID`` resume, and is pushed to each subscriber's own bounded buffer. Publishing
never blocks: a subscriber whose buffer is full is dropped (its stream ends; the browser
reconnects with ``Last-Event-ID`` and resumes from history), so one slow client never
delays the others. Use from the event loop thread only.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections import deque
from dataclasses import dataclass
from typing import Any

import structlog

log = structlog.get_logger(__name__)

EVENT_TYPES = frozenset(
    {"finding.new", "finding.updated", "scan.progress", "demo.step", "heartbeat"}
)


@dataclass
class Subscriber:
    queue: asyncio.Queue[dict[str, Any] | None]
    dropped: bool = False
    delivered: int = 0
    id: int = 0


class EventBus:
    def __init__(self, *, history: int = 1000, client_buffer: int = 256) -> None:
        self.client_buffer = client_buffer
        self._history: deque[dict[str, Any]] = deque(maxlen=history)
        self._subs: dict[int, Subscriber] = {}
        self._seq = 0
        self._next_sub = 0
        self.dropped_clients = 0

    @property
    def seq(self) -> int:
        """The last sequence number handed out (0 before any event)."""
        return self._seq

    def publish(self, type_: str, **payload: Any) -> dict[str, Any]:
        """Stamp, store and fan out one event. Never blocks, never raises into the caller."""
        if type_ not in EVENT_TYPES or type_ == "heartbeat":
            raise ValueError(f"unknown event type: {type_}")
        self._seq += 1
        event = {"type": type_, "seq": self._seq, **payload}
        self._history.append(event)
        for sub in list(self._subs.values()):
            self._offer(sub, event)
        return event

    def _offer(self, sub: Subscriber, event: dict[str, Any]) -> None:
        if sub.dropped:
            return
        try:
            sub.queue.put_nowait(event)
        except asyncio.QueueFull:
            sub.dropped = True
            self.dropped_clients += 1
            self._subs.pop(sub.id, None)
            log.warning("sse.client_dropped", client=sub.id, buffer=self.client_buffer)

    def subscribe(self, last_event_id: str | int | None = None) -> Subscriber:
        """A new subscriber; with ``last_event_id`` it first gets the newer history events."""
        self._next_sub += 1
        last = _parse_id(last_event_id)
        replay = [e for e in self._history if e["seq"] > last] if last is not None else []
        # The replayed backlog doesn't count against the live buffer.
        queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(
            maxsize=self.client_buffer + len(replay)
        )
        sub = Subscriber(queue=queue, id=self._next_sub)
        for event in replay:
            queue.put_nowait(event)
        self._subs[sub.id] = sub
        return sub

    def unsubscribe(self, sub: Subscriber) -> None:
        self._subs.pop(sub.id, None)

    def close(self) -> None:
        """End every stream (server shutdown)."""
        for sub in list(self._subs.values()):
            sub.dropped = True
            with contextlib.suppress(asyncio.QueueFull):
                sub.queue.put_nowait(None)
        self._subs.clear()

    def recent(self, type_: str | None = None) -> list[dict[str, Any]]:
        """Events still in the resume history (optionally one type), oldest first."""
        return [e for e in self._history if type_ is None or e["type"] == type_]

    def subscribers(self) -> int:
        return len(self._subs)

    def heartbeat(self) -> dict[str, Any]:
        """A heartbeat carries the current seq but is not stored or numbered."""
        return {"type": "heartbeat", "seq": self._seq}


def format_sse(event: dict[str, Any], *, with_id: bool = True) -> str:
    """One SSE frame: ``id:`` (seq), ``event:`` (type) and ``data:`` (JSON)."""
    data = json.dumps(event, default=str, separators=(",", ":"))
    head = f"id: {event['seq']}\n" if with_id else ""
    return f"{head}event: {event['type']}\ndata: {data}\n\n"


def _parse_id(value: str | int | None) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
