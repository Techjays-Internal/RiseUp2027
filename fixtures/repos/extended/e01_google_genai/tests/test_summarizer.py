import types

from summarizer import tools
from summarizer.summarizer import Summarizer


class FakeClient:
    def __init__(self, reply):
        self.calls = []
        self.models = types.SimpleNamespace(generate_content=self._gen)
        self.reply = reply

    def _gen(self, model, contents):
        self.calls.append(contents)
        return types.SimpleNamespace(text=self.reply)


def test_summarize_prompt():
    client = FakeClient("short")
    assert Summarizer(client).summarize("long text", 2) == "short"
    assert "at most 2 sentences" in client.calls[0]
    assert "long text" in client.calls[0]


def test_summarize_in_translates(monkeypatch):
    summary_client = FakeClient("short")
    translate_client = FakeClient("court")
    monkeypatch.setattr(tools, "_client", lambda: translate_client)
    out = Summarizer(summary_client).summarize_in("long text", "French")
    assert out == "court"
    assert "French" in translate_client.calls[0]
    assert "short" in translate_client.calls[0]
