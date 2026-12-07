"""``GET /api/stream``: server-sent events (M09-T04).

Each frame: ``id: <seq>``, ``event: <type>``, ``data: <StreamEvent JSON>``. Reconnecting with
``Last-Event-ID`` (header, or the ``last_event_id`` query parameter) replays newer events
from the bus history, so nothing is duplicated or skipped (within ``server.sse_history``).
Heartbeats are sent when idle and carry no ``id``. A client too slow to keep up is dropped
by the bus; its stream ends here.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator

from fastapi import APIRouter, Header, Query, Request
from fastapi.responses import StreamingResponse

from telltale_server.api.read import runtime
from telltale_server.app.events import format_sse

router = APIRouter(prefix="/api")


@router.get("/stream")
async def stream(
    request: Request,
    last_event_id_header: str | None = Header(None, alias="Last-Event-ID"),
    last_event_id: str | None = Query(
        None, description="Same as the Last-Event-ID header (clients that can't set headers)"
    ),
) -> StreamingResponse:
    rt = runtime(request)
    # The header wins: a browser EventSource reconnect sends it with the newest ID it saw,
    # while a query value would still hold the ID of the first connect.
    resume = last_event_id_header if last_event_id_header is not None else last_event_id
    sub = rt.bus.subscribe(resume)
    heartbeat_s = rt.settings.server.sse_heartbeat_s

    async def frames() -> AsyncIterator[str]:
        try:
            yield "retry: 2000\n\n"
            while not sub.dropped:
                try:
                    event = await asyncio.wait_for(sub.queue.get(), heartbeat_s)
                except TimeoutError:
                    if await request.is_disconnected():
                        break
                    yield format_sse(rt.bus.heartbeat(), with_id=False)
                    continue
                if event is None:
                    break
                sub.delivered += 1
                yield format_sse(event)
            # dropped: flush what is already buffered is pointless; the client resumes
        finally:
            rt.bus.unsubscribe(sub)

    return StreamingResponse(
        frames(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
