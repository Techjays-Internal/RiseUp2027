import types

from layered.app import handle
from layered.assistant import Assistant
from layered.llm_client import LLMClient


def test_layers_pass_through():
    calls = []

    def create(**kw):
        calls.append(kw)
        return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="Use the portal.")])

    sdk = types.SimpleNamespace(messages=types.SimpleNamespace(create=create))
    assistant = Assistant(LLMClient(client=sdk, model="m"))
    assert handle("  reset VPN?  ", assistant) == "Use the portal."
    assert calls[0]["messages"][0]["content"] == "reset VPN?"
    assert calls[0]["model"] == "m"
    assert len(assistant.history) == 2
