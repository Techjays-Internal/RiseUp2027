import types

from layered.core import Engine
from layered.service import Assistant
from layered.transport import ClaudeTransport


def _client(seen):
    def create(**kw):
        seen.append(kw)
        return types.SimpleNamespace(content=[types.SimpleNamespace(text="  hi there ")])

    return types.SimpleNamespace(messages=types.SimpleNamespace(create=create))


def test_three_layers_reach_transport():
    seen = []
    assistant = Assistant(Engine(ClaudeTransport(_client(seen))))
    assert assistant.answer(" hello ") == "hi there"
    assert seen[0]["messages"] == [{"role": "user", "content": "hello"}]


def test_history_is_forwarded():
    seen = []
    assistant = Assistant(Engine(ClaudeTransport(_client(seen))))
    assistant.answer("one")
    assistant.answer("two")
    assert len(seen[1]["messages"]) == 3
