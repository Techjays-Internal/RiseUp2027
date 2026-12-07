import types

from weather import tools
from weather.agent import WeatherAgent


def _msg(content=None, tool_calls=None):
    return types.SimpleNamespace(
        choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))]
    )


class FakeClient:
    def __init__(self, replies):
        self.replies = replies
        self.chat = types.SimpleNamespace(completions=types.SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        assert kwargs["tools"] == tools.TOOLS
        return self.replies.pop(0)


def test_agent_uses_tool(monkeypatch):
    monkeypatch.setattr(tools.requests, "get", lambda *a, **kw: types.SimpleNamespace(json=lambda: {"temp": 21}))
    call = types.SimpleNamespace(id="1", function=types.SimpleNamespace(name="get_weather", arguments='{"city": "Paris"}'))
    agent = WeatherAgent(client=FakeClient([_msg(tool_calls=[call]), _msg(content="21C")]))
    assert agent.run("Weather in Paris?") == "21C"
