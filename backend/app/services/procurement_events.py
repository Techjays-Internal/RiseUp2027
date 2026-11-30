"""Live procurement events: persisted to MongoDB + pushed to in-process subscribers (SSE).

A page opened late (or reconnecting with Last-Event-ID) replays from MongoDB, then
continues live. Sellers only receive events for their own negotiation threads.
"""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict
from collections.abc import AsyncIterator

from beanie import PydanticObjectId

from app.models.procurement import ProcurementEventDocument
from app.repositories import procurement_repository as repo
from app.schemas.procurement import ProcurementEvent

TERMINAL = {"run_completed", "run_failed"}
HEARTBEAT_S = 15

_subscribers: dict[PydanticObjectId, set[asyncio.Queue]] = defaultdict(set)
_seq: dict[PydanticObjectId, int] = {}
_seq_lock = asyncio.Lock()


def to_schema(doc: ProcurementEventDocument) -> ProcurementEvent:
    return ProcurementEvent(
        seq=doc.seq, at=doc.at, type=doc.type, thread_id=str(doc.thread_id) if doc.thread_id else None, data=doc.data
    )


async def publish(
    run_id: PydanticObjectId, type: str, data: dict | None = None, thread_id: PydanticObjectId | None = None
) -> ProcurementEvent:
    async with _seq_lock:
        if run_id not in _seq:
            _seq[run_id] = await repo.last_seq(run_id)
        _seq[run_id] += 1
        seq = _seq[run_id]
    doc = await repo.insert_event(
        ProcurementEventDocument(run_id=run_id, seq=seq, type=type, thread_id=thread_id, data=data or {})
    )
    event = to_schema(doc)
    for q in list(_subscribers.get(run_id, ())):
        q.put_nowait(event)
    if type in TERMINAL:
        _seq.pop(run_id, None)
    return event


def _sse(event: ProcurementEvent) -> str:
    return f"id: {event.seq}\nevent: procurement\ndata: {json.dumps(event.model_dump(mode='json'))}\n\n"


async def stream(
    run_id: PydanticObjectId,
    *,
    after: int = 0,
    thread_ids: list[PydanticObjectId] | None = None,
    is_finished: bool = False,
) -> AsyncIterator[str]:
    """SSE stream: replay persisted events after `after`, then live ones until the run ends."""
    allowed = {str(t) for t in thread_ids} if thread_ids is not None else None
    queue: asyncio.Queue = asyncio.Queue()
    _subscribers[run_id].add(queue)  # subscribe before replay so nothing falls in the gap
    try:
        last = after
        for doc in await repo.events_after(run_id, after, thread_ids):
            ev = to_schema(doc)
            last = ev.seq
            yield _sse(ev)
            if ev.type in TERMINAL:
                return
        if is_finished:
            return
        while True:
            try:
                ev: ProcurementEvent = await asyncio.wait_for(queue.get(), timeout=HEARTBEAT_S)
            except TimeoutError:
                yield ": keep-alive\n\n"
                continue
            if ev.seq <= last:
                continue
            last = ev.seq
            if ev.type in TERMINAL:
                yield _sse(ev)
                return
            if allowed is not None and ev.thread_id not in allowed:
                continue
            yield _sse(ev)
    finally:
        _subscribers[run_id].discard(queue)
        if not _subscribers[run_id]:
            _subscribers.pop(run_id, None)
