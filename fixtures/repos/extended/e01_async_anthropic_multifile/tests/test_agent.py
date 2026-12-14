import asyncio
import types

from agent.loop import run_agent
from agent.tools import calendar as calendar_tool
from agent.tools import email as email_tool


def _text(text):
    return types.SimpleNamespace(type="text", text=text)


def _use(id_, name, **inp):
    return types.SimpleNamespace(type="tool_use", id=id_, name=name, input=inp)


def _resp(stop, *blocks):
    return types.SimpleNamespace(stop_reason=stop, content=list(blocks))


class FakeHttp:
    posted = []

    def __init__(self, timeout):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def post(self, url, json, headers):
        FakeHttp.posted.append(json)
        return types.SimpleNamespace(status_code=202, raise_for_status=lambda: None)


def _client(replies, seen):
    async def create(**kw):
        seen.append(list(kw["messages"]))
        return replies.pop(0)

    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def test_tools_run_and_loop_finishes(monkeypatch):
    monkeypatch.setattr(email_tool.httpx, "AsyncClient", FakeHttp)
    monkeypatch.setattr(calendar_tool, "EVENTS", [])
    FakeHttp.posted.clear()
    replies = [
        _resp(
            "tool_use",
            _use("t1", "create_event", title="Standup", start="2026-01-05T09:00"),
            _use("t2", "send_email", to="bob@example.test", subject="Standup", body="Booked"),
        ),
        _resp("end_turn", _text("Done")),
    ]
    seen = []
    assert asyncio.run(run_agent("book it", _client(replies, seen))) == "Done"
    assert calendar_tool.EVENTS[0]["title"] == "Standup"
    assert FakeHttp.posted == [{"to": "bob@example.test", "subject": "Standup", "body": "Booked"}]
    assert [r["tool_use_id"] for r in seen[1][-1]["content"]] == ["t1", "t2"]


def test_turn_limit():
    replies = [_resp("tool_use", _use("x", "create_event", title="A", start="s")) for _ in range(2)]
    assert asyncio.run(run_agent("loop", _client(replies, []), max_turns=2)) == "turn limit reached"
