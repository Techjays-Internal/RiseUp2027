import json

import pytest
from langchain_core.messages import HumanMessage

from standup_copilot.data.datasources.chat_model import make_chat_model

FORBIDDEN = {"temperature", "top_p", "max_tokens", "max_completion_tokens",
             "stop", "seed", "response_format"}


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "env-model")


def test_make_chat_model_payload_has_no_forbidden_params(env):
    model = make_chat_model("claude")
    payload = model._get_request_payload([HumanMessage("x")])
    assert not FORBIDDEN & payload.keys(), payload.keys()
    assert payload["model"] == "claude"
    assert model.max_retries == 0
    assert model.request_timeout == 150


def test_make_chat_model_reads_env_at_call_time(env, monkeypatch):
    assert make_chat_model().model_name == "env-model"
    monkeypatch.setenv("OPENAI_MODEL", "later-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:2/v1")
    model = make_chat_model()
    assert model.model_name == "later-model"
    assert model.openai_api_base == "http://127.0.0.1:2/v1"


def test_make_chat_model_defaults_model_to_claude(env, monkeypatch):
    monkeypatch.delenv("OPENAI_MODEL")
    assert make_chat_model().model_name == "claude"


def _response(arguments: str) -> dict:
    return {
        "id": "r1", "object": "chat.completion", "created": 0, "model": "claude",
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None,
            "tool_calls": [
                {"id": "ok", "type": "function",
                 "function": {"name": "search_tracker", "arguments": '{"query": "x"}'}},
                {"id": "bad", "type": "function",
                 "function": {"name": "list_open_items", "arguments": arguments}},
            ]}}],
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
    }


@pytest.mark.parametrize("arguments", ["[1]", '"text"', "3"])
def test_non_object_arguments_become_invalid_tool_calls(env, arguments):
    message = make_chat_model()._create_chat_result(_response(arguments)).generations[0].message
    assert message.tool_calls == [
        {"name": "search_tracker", "args": {"query": "x"}, "id": "ok", "type": "tool_call"}]
    [bad] = message.invalid_tool_calls
    assert (bad["id"], bad["name"], bad["args"]) == ("bad", "list_open_items", arguments)
    assert message.usage_metadata["input_tokens"] == 3


@pytest.mark.parametrize("arguments", ['{"a": 1}', "", "null", "{bad"])
def test_other_arguments_parse_as_langchain_does(env, arguments):
    message = make_chat_model()._create_chat_result(_response(arguments)).generations[0].message
    ids = [c["id"] for c in message.tool_calls] + [c["id"] for c in message.invalid_tool_calls]
    assert sorted(ids) == ["bad", "ok"]
    assert json.dumps(message.tool_calls)  # still serialisable
