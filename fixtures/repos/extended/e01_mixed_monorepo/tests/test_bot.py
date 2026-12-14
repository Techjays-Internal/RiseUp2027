import types

import bot


def _text(t):
    return types.SimpleNamespace(type="text", text=t)


def _use(i, name, inp):
    return types.SimpleNamespace(type="tool_use", id=i, name=name, input=inp)


def _client(replies, seen):
    def create(**kw):
        seen.append([dict(m) for m in kw["messages"]])
        return types.SimpleNamespace(content=replies.pop(0))

    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def test_get_ticket():
    assert bot.get_ticket("T-100")["status"] == "open"
    assert bot.get_ticket("nope") == {"error": "not found"}


def test_run_uses_tool_then_answers():
    seen = []
    replies = [[_use("u1", "get_ticket", {"ticket_id": "T-101"})], [_text("It is closed.")]]
    assert bot.run("T-101?", client=_client(replies, seen)) == "It is closed."
    result = seen[1][-1]["content"][0]
    assert result["tool_use_id"] == "u1"
    assert "closed" in result["content"]
