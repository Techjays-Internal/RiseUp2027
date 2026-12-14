import types

import pytest

from agent import Agent
from tools import TOOLS


def _resp(content=None, tool_calls=None):
    msg = types.SimpleNamespace(content=content, tool_calls=tool_calls)
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])


def test_registry_and_tools():
    assert {"calculator", "convert_currency"} <= set(TOOLS)
    assert TOOLS["calculator"]["fn"]("2 * (3 + 4)") == 14
    assert TOOLS["convert_currency"]["fn"]("100", "USD/EUR") == 92.0
    with pytest.raises(ValueError):
        TOOLS["calculator"]["fn"]("__import__('os')")


def test_agent_uses_partial_and_tools():
    call = types.SimpleNamespace(
        id="c1", function=types.SimpleNamespace(name="calculator", arguments='{"expression": "6*7"}')
    )
    replies = [_resp(tool_calls=[call]), _resp(content="42")]
    seen = []

    def create(**kw):
        seen.append(kw)
        return replies.pop(0)

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    assert Agent(client).run("6*7?") == "42"
    assert seen[0]["model"]
    assert seen[1]["messages"][-1]["content"] == "42"
