import types

from qa.agent import ask
from qa.cli_help import help_text
from qa.examples_doc import example_usage


def test_ask_uses_fake_client():
    seen = {}

    def create(**kw):
        seen.update(kw)
        msg = types.SimpleNamespace(content="42")
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)])

    client = types.SimpleNamespace(
        chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create))
    )
    assert ask("meaning?", client=client, model="m") == "42"
    assert seen["model"] == "m"
    assert seen["messages"][-1]["content"] == "meaning?"


def test_decoys_are_inert():
    assert "OPENAI_API_KEY" in help_text()
    assert example_usage() is None
