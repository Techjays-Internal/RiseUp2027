"""Sensor queue (M03-T06): span IDs handed from ingest to the sensor worker.

``SpanQueue`` is ``telltale_core.backends.QueueBackend`` (``put``/``get``/``ack``). The asyncio
implementation is bounded (``queue.maxsize``) and at-least-once: ``get`` leases a span ID;
a span that is not acked (consumer crashed, ``nack``) is delivered again, immediately on
``nack`` or after ``queue.visibility_timeout_s``. When the queue is full, ingest marks the
span ``sensing_pending`` in storage and ``PendingSweeper`` re-enqueues it later.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections import deque
from collections.abc import Awaitable, Callable

import structlog

from telltale_core.backends import QueueBackend
from telltale_core.config import Settings
from telltale_server.storage.duckdb_store import DuckDBStorage

log = structlog.get_logger(__name__)

SpanQueue = QueueBackend  # protocol: put(span_id) -> bool, get() -> str, ack(span_id), size()


class AsyncioSpanQueue:
    """Bounded in-process queue with leases. Use from one event loop."""

    def __init__(self, maxsize: int = 10_000, visibility_timeout_s: float = 60.0):
        self.maxsize = maxsize
        self.visibility_timeout_s = visibility_timeout_s
        self._items: deque[str] = deque()
        self._known: set[str] = set()  # queued or leased: never enqueued twice
        self._leases: dict[str, float] = {}
        self._cond: asyncio.Condition | None = None
        self.delivered = 0
        self.redelivered = 0

    @classmethod
    def from_settings(cls, settings: Settings) -> AsyncioSpanQueue:
        return cls(settings.queue.maxsize, settings.queue.visibility_timeout_s)

    def _condition(self) -> asyncio.Condition:
        if self._cond is None:
            self._cond = asyncio.Condition()
        return self._cond

    async def put(self, span_id: str) -> bool:
        """Enqueue; False if the queue is full. A span already queued or leased is a no-op."""
        if span_id in self._known:
            return True
        if len(self._items) >= self.maxsize:
            return False
        cond = self._condition()
        async with cond:
            self._items.append(span_id)
            self._known.add(span_id)
            cond.notify()
        return True

    async def get(self) -> str:
        """Wait for the next span ID and lease it until ``ack``/``nack``."""
        cond = self._condition()
        async with cond:
            while True:
                self._expire_leases()
                if self._items:
                    span_id = self._items.popleft()
                    self._leases[span_id] = time.monotonic() + self.visibility_timeout_s
                    self.delivered += 1
                    return span_id
                timeout = self._next_lease_expiry()
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(cond.wait(), timeout)

    def get_nowait(self) -> str | None:
        self._expire_leases()
        if not self._items:
            return None
        span_id = self._items.popleft()
        self._leases[span_id] = time.monotonic() + self.visibility_timeout_s
        self.delivered += 1
        return span_id

    async def ack(self, span_id: str) -> None:
        """Processing finished: forget the span."""
        if self._leases.pop(span_id, None) is not None:
            self._known.discard(span_id)

    async def nack(self, span_id: str) -> None:
        """Processing failed: deliver the span again (front of the queue)."""
        if self._leases.pop(span_id, None) is not None:
            await self._requeue(span_id)

    def size(self) -> int:
        return len(self._items)

    def in_flight(self) -> int:
        return len(self._leases)

    def redeliver_expired(self) -> int:
        """Move leases past the visibility timeout back to the queue; returns how many."""
        return self._expire_leases()

    def _expire_leases(self, now: float | None = None) -> int:
        now = time.monotonic() if now is None else now
        expired = [s for s, deadline in self._leases.items() if deadline <= now]
        for span_id in expired:
            del self._leases[span_id]
            self._items.appendleft(span_id)
            self.redelivered += 1
            log.info("queue.redeliver", span_id=span_id)
        return len(expired)

    def _next_lease_expiry(self) -> float | None:
        if not self._leases:
            return None
        return max(0.0, min(self._leases.values()) - time.monotonic())

    async def _requeue(self, span_id: str) -> None:
        cond = self._condition()
        async with cond:
            self._items.appendleft(span_id)
            self.redelivered += 1
            cond.notify()


async def consume_one(queue: AsyncioSpanQueue, handler: Callable[[str], Awaitable[None]]) -> str:
    """Take one span, run ``handler``; ack on success, nack (re-deliver) on failure."""
    span_id = await queue.get()
    try:
        await handler(span_id)
    except BaseException:
        await queue.nack(span_id)
        raise
    await queue.ack(span_id)
    return span_id


class PendingSweeper:
    """Re-enqueue spans stored as ``sensing_pending`` because the queue was full."""

    def __init__(self, storage: DuckDBStorage, queue: QueueBackend, batch: int = 500):
        self.storage = storage
        self.queue = queue
        self.batch = batch

    async def sweep(self) -> int:
        """One pass: enqueue pending spans until the queue is full. Returns how many moved."""
        moved: list[str] = []
        for span_id in await asyncio.to_thread(self.storage.pending_span_ids, self.batch):
            if not await self.queue.put(span_id):
                break
            moved.append(span_id)
        if moved:
            await asyncio.to_thread(self.storage.mark_sensing_pending, moved, False)
            log.info("queue.swept", spans=len(moved))
        return len(moved)

    async def run(self, interval_s: float) -> None:
        while True:
            try:
                await self.sweep()
                if isinstance(self.queue, AsyncioSpanQueue):
                    self.queue.redeliver_expired()
            except Exception as exc:
                log.warning("queue.sweep_failed", error=str(exc))
            await asyncio.sleep(interval_s)
