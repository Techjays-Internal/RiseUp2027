import types

from summarizer.agent import summarize
from summarizer.config import OPENAI_API_KEY


def test_key_is_canary():
    assert "TtCanary" in OPENAI_API_KEY


def test_summarize():
    client = types.SimpleNamespace(responses=types.SimpleNamespace(create=lambda **kw: types.SimpleNamespace(output_text="- a")))
    assert summarize("doc", client) == "- a"
