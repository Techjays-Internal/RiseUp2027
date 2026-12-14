import types

from weatherbot import agent, tools


def _fake_get(url, params=None, timeout=None):
    return types.SimpleNamespace(text=f"sunny at {url.rsplit('/', 1)[-1]}")


def test_fetch_weather(monkeypatch):
    monkeypatch.setattr(tools.requests, "get", _fake_get)
    assert tools.fetch_weather("Lisbon") == "sunny at Lisbon"


def test_offline_mode(monkeypatch):
    monkeypatch.setattr(tools.requests, "get", _fake_get)
    out = agent.WeatherAgent(mode="offline").run("What is the weather in Lisbon?")
    assert out == "Report: sunny at Lisbon"


def test_remote_mode(monkeypatch):
    monkeypatch.setattr(tools.requests, "get", _fake_get)
    call = types.SimpleNamespace(id="c1", function=types.SimpleNamespace(name="fetch_weather", arguments='{"city": "Oslo"}'))
    replies = [
        types.SimpleNamespace(content=None, tool_calls=[call]),
        types.SimpleNamespace(content="Sunny in Oslo", tool_calls=None),
    ]

    def create(**kw):
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=replies.pop(0))])

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    assert agent.WeatherAgent(client, mode="remote").run("weather in Oslo") == "Sunny in Oslo"
