import types

from weatherbot import bot


def test_two_call_tool_flow(monkeypatch):
    use = types.SimpleNamespace(type="tool_use", id="tu1", input={"location": "San Francisco"})
    replies = [
        types.SimpleNamespace(stop_reason="tool_use", role="assistant", content=[use]),
        types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(text="It's 73F in SF.")]),
    ]
    seen = []

    def create(**kw):
        seen.append(kw["messages"])
        return replies.pop(0)

    monkeypatch.setattr(bot, "client", types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    assert bot.ask_weather("What is the weather in San Francisco?") == "It's 73F in SF."
    result = seen[1][-1]["content"][0]
    assert result["tool_use_id"] == "tu1"
    assert result["content"][0]["text"] == "The weather is 73f"
