import asyncio
import types

from mathbot import bot
from mathbot.calculator import calculator


def _resp(content=None, tool_calls=None):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))])


def test_calculator():
    assert calculator("2 * (3 + 4)") == 14


def test_reply_with_tool(monkeypatch):
    call = types.SimpleNamespace(id="1", function=types.SimpleNamespace(arguments='{"expression": "6*7"}'))
    replies = [_resp(tool_calls=[call]), _resp(content="42")]
    monkeypatch.setattr(bot.litellm, "completion", lambda **kw: replies.pop(0), raising=False)
    assert bot.Bot().reply([{"role": "user", "content": "6 times 7?"}]) == "42"


def test_areply(monkeypatch):
    async def acompletion(**kw):
        return _resp(content="ok")

    monkeypatch.setattr(bot.litellm, "acompletion", acompletion, raising=False)
    assert asyncio.run(bot.Bot().areply([])) == "ok"
