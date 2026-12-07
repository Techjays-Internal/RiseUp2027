"""The SSE stream: one frame per new message and one per state or busy change."""

import asyncio
import json

from support_resolver.config import Settings
from support_resolver.web import appdb
from support_resolver.web.events import session_stream
from support_resolver.web.service import ChatService

NOW = "2026-12-08T10:00:00"


def _frames(gen_factory) -> list[str]:
    async def collect():
        return [f async for f in gen_factory()]
    return asyncio.run(collect())


def _parse(frame: str) -> tuple[str, dict]:
    event, data = frame.rstrip("\n").split("\n")
    assert event.startswith("event: ") and data.startswith("data: ")
    return event[len("event: "):], json.loads(data[len("data: "):])


def _service(tmp_path):
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", runs_dir=tmp_path / "runs")
    return ChatService(tmp_path / "web", settings)


def test_stream_yields_new_messages_and_state(tmp_path):
    svc = _service(tmp_path)
    try:
        cust = svc.customers()[0]
        sid = appdb.open_session_for(svc.app_path, cust["id"], cust["email"], NOW)["id"]
        first = appdb.add_message(svc.app_path, sid, "customer", "hello", NOW)
        appdb.add_message(svc.app_path, sid, "agent", "hi there", NOW, run_id="r1")
        appdb.add_message(svc.app_path, sid, "customer", "refund please", NOW)
        frames = _frames(lambda: session_stream(svc, sid, after_id=first, poll_s=0.01, max_polls=2))
        assert all(f.endswith("\n\n") for f in frames)
        parsed = [_parse(f) for f in frames]
        messages = [d for e, d in parsed if e == "message"]
        states = [d for e, d in parsed if e == "state"]
        assert [m["text"] for m in messages] == ["hi there", "refund please"]
        assert states == [{"state": "active", "busy": False}]  # unchanged on the second poll: one frame
    finally:
        svc.shutdown()


def test_stream_reports_changes_and_stops_when_closed(tmp_path):
    svc = _service(tmp_path)
    try:
        cust = svc.customers()[0]
        sid = appdb.open_session_for(svc.app_path, cust["id"], cust["email"], NOW)["id"]
        appdb.claim_turn(svc.app_path, sid)
        appdb.add_message(svc.app_path, sid, "customer", "hello", NOW)

        async def scenario():
            out = []
            async for frame in session_stream(svc, sid, after_id=0, poll_s=0.01, max_polls=50):
                out.append(_parse(frame))
                if len(out) == 2:  # the message and the busy state: finish the turn and close
                    appdb.add_message(svc.app_path, sid, "agent", "done", NOW, run_id="r1")
                    appdb.finish_turn(svc.app_path, sid, "resolved", "2026-12-08T10:00:00")
                    svc.close(sid)
            return out

        parsed = asyncio.run(scenario())
        assert parsed[1] == ("state", {"state": "active", "busy": True})
        assert [d["text"] for e, d in parsed if e == "message"] == ["hello", "done", "This chat was closed."]
        assert parsed[-1] == ("state", {"state": "closed", "busy": False})
        assert len(parsed) == 5  # stopped once closed and drained, well before max_polls
    finally:
        svc.shutdown()


def test_stream_keeps_polling_for_a_closing_message_written_after_the_state_flip(tmp_path):
    svc = _service(tmp_path)
    try:
        cust = svc.customers()[0]
        sid = appdb.open_session_for(svc.app_path, cust["id"], cust["email"], NOW)["id"]
        appdb.finish_turn(svc.app_path, sid, "closed", "2026-12-08T10:00:00")  # state flips first, message comes later

        async def scenario():
            out = []
            async for frame in session_stream(svc, sid, after_id=0, poll_s=0.01, max_polls=50):
                out.append(_parse(frame))
                if len(out) == 1:  # the state frame, before the second poll: now write the message
                    appdb.add_message(svc.app_path, sid, "system", "This chat was closed.", NOW)
            return out

        parsed = asyncio.run(scenario())
        assert [d["text"] for e, d in parsed if e == "message"] == ["This chat was closed."]
    finally:
        svc.shutdown()
