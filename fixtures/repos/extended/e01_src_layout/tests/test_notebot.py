import types

import pytest

from notebot import tools
from notebot.agent import NoteBot


@pytest.fixture(autouse=True)
def clean_notes(monkeypatch):
    monkeypatch.setattr(tools, "NOTES", [])


def _resp(stop_reason, *blocks):
    return types.SimpleNamespace(stop_reason=stop_reason, content=list(blocks))


def _use(id, name, **inp):
    return types.SimpleNamespace(type="tool_use", id=id, name=name, input=inp)


def test_search_notes_filters():
    tools.take_note("Buy milk")
    tools.take_note("Call Ana")
    assert tools.search_notes("milk") == ["Buy milk"]


def test_agent_takes_then_searches():
    replies = [
        _resp("tool_use", _use("t1", "take_note", text="buy milk")),
        _resp("tool_use", _use("t2", "search_notes", query="milk")),
        _resp("end_turn", types.SimpleNamespace(type="text", text="Found: buy milk")),
    ]
    seen = []

    def create(**kw):
        seen.append(len(kw["messages"]))
        return replies.pop(0)

    client = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    assert NoteBot(client).run("remember milk") == "Found: buy milk"
    assert tools.NOTES == ["buy milk"]
    assert seen == [1, 3, 5]
