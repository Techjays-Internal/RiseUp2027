"""The model wrapper must survive brief gateway 5xx errors and must not retry client errors.
Uses a fake client: no model calls."""

from types import SimpleNamespace

import httpx
import pytest
from openai import APIStatusError

from cia.llm import LLM, LLMError
from cia.tracing import Tracer


def _status_error(code: int) -> APIStatusError:
    req = httpx.Request("POST", "http://test/v1/chat/completions")
    return APIStatusError(f"Error code: {code}", response=httpx.Response(code, request=req), body=None)


def _ok():
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="{}"))],
                           usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1))


def _llm(monkeypatch, outcomes):
    llm = LLM(Tracer("test", "none"))
    monkeypatch.setattr(LLM, "RETRY_DELAYS_S", (0, 0, 0))
    calls = []

    def create(**_):
        calls.append(1)
        out = outcomes.pop(0)
        if isinstance(out, Exception):
            raise out
        return out

    llm.client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    return llm, calls


def test_gateway_500_is_retried_then_succeeds(monkeypatch):
    llm, calls = _llm(monkeypatch, [_status_error(500), _status_error(503), _ok()])
    assert llm.chat([{"role": "user", "content": "hi"}], "t") == "{}"
    assert len(calls) == 3
    assert llm.tracer.summary()["llm_calls"] == 1


def test_gateway_500_gives_up_after_retries(monkeypatch):
    llm, calls = _llm(monkeypatch, [_status_error(500)] * 4)
    with pytest.raises(LLMError):
        llm.chat([{"role": "user", "content": "hi"}], "t")
    assert len(calls) == 4


def test_client_error_is_not_retried(monkeypatch):
    llm, calls = _llm(monkeypatch, [_status_error(400)])
    with pytest.raises(LLMError):
        llm.chat([{"role": "user", "content": "hi"}], "t")
    assert len(calls) == 1
