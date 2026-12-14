import types

from picker.agent import Router
from picker.config import pick_model


def _resp(content=None, tool_calls=None):
    return types.SimpleNamespace(choices=[types.SimpleNamespace(message=types.SimpleNamespace(content=content, tool_calls=tool_calls))])


def test_pick_model_env_override(monkeypatch):
    assert pick_model("smart") == "gpt-4o"
    monkeypatch.setenv("PICKER_MODEL_SMART", "custom-model")
    assert pick_model("smart") == "custom-model"
    assert pick_model("unknown") == "gpt-4o-mini"


def test_run_uses_runtime_model_and_tool(monkeypatch):
    monkeypatch.setenv("PICKER_MODEL_FAST", "tiny")
    seen = []
    call = types.SimpleNamespace(id="1", function=types.SimpleNamespace(arguments='{"sku": "sku-1"}'))
    replies = [_resp(tool_calls=[call]), _resp(content="9.99")]

    def create(**kw):
        seen.append(kw["model"])
        return replies.pop(0)

    client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    assert Router(client).run("price of sku-1?") == "9.99"
    assert seen == ["tiny", "tiny"]
