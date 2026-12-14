import types

from faqbot import assistant
from faqbot.tools import lookup_faq


def test_lookup_faq():
    assert "2 days" in lookup_faq("shipping")


def test_ask_runs_tool(monkeypatch):
    use = types.SimpleNamespace(type="tool_use", id="t1", input={"topic": "returns"})
    replies = [
        types.SimpleNamespace(stop_reason="tool_use", content=[use]),
        types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(text="30 days")]),
    ]
    seen = []

    def create(**kw):
        seen.append(kw["messages"][-1])
        return replies.pop(0)

    monkeypatch.setattr(assistant, "client", types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
    assert assistant.ask("Can I return it?") == "30 days"
    assert "30 days" in str(seen[-1])
