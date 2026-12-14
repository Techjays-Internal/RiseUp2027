"""Server-sent events for one chat session: new messages, and state or busy changes."""

import asyncio
import json
from collections.abc import AsyncIterator

from support_resolver.web import appdb


def frame(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


async def session_stream(service, session_id: str, after_id: int, poll_s: float = 0.5,
                         max_polls: int | None = None) -> AsyncIterator[str]:
    """Poll app.db and yield SSE frames until the session is closed and drained (or max_polls runs out).

    The state can flip to `closed` just before the closing system message is written, so the stream
    stops only after two consecutive polls that both saw `closed` and no new message.
    """
    last_id, last_state, polls, quiet_closed = after_id, None, 0, 0
    while max_polls is None or polls < max_polls:
        polls += 1
        session = await asyncio.to_thread(appdb.get_session, service.app_path, session_id)
        if session is None:
            return
        messages = await asyncio.to_thread(appdb.messages_after, service.app_path, session_id, last_id)
        for m in messages:
            last_id = m["id"]
            yield frame("message", m)
        state = {"state": session["state"], "busy": bool(session["busy"])}
        if state != last_state:
            last_state = state
            yield frame("state", state)
        quiet_closed = quiet_closed + 1 if session["state"] == "closed" and not messages else 0
        if quiet_closed >= 2:
            return
        await asyncio.sleep(poll_s)
