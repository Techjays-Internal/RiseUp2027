"""Retries with backoff on transient LLM failures (fake local server)."""
from __future__ import annotations

import dataclasses
import json

import pytest
from pydantic import BaseModel

from verdictiq.config import get_settings
from verdictiq.llm import LLMError, LLMUnavailable, SubAPILLM, backoff_s
from verdictiq.trace import Tracer


class Out(BaseModel):
    explanation: str


GOOD = {"id": "x", "object": "chat.completion", "created": 0, "model": "fake",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps({"explanation": "ok"})},
                     "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}
ERR = {"error": {"message": "boom"}}


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr("verdictiq.llm.time.sleep", lambda s: None)
    monkeypatch.setattr("verdictiq.llm.random.uniform", lambda a, b: 1.0)


def _client(url, **kw):
    return SubAPILLM(dataclasses.replace(get_settings("subapi"), base_url=url, api_key="test", **kw))


def _call(llm, tracer):
    return llm.complete_json(system="s", user="{}", schema=Out, purpose="report", node="report", tracer=tracer)


def test_500_then_200_retries_once(fake_server):
    fake_server["script"] = [(500, ERR, {}, 0), (200, GOOD, {}, 0)]
    tracer = Tracer(write=False)
    assert _call(_client(fake_server["url"]), tracer).explanation == "ok"
    retries = [e for e in tracer.events if e.kind == "retry"]
    assert len(retries) == 1 and retries[0].name == "http_5xx" and retries[0].meta["backoff_ms"] == 1000.0
    assert tracer.llm_calls == 1


def test_timeout_then_200_retries(fake_server):
    fake_server["script"] = [(200, GOOD, {}, 1.0), (200, GOOD, {}, 0)]
    tracer = Tracer(write=False)
    assert _call(_client(fake_server["url"], timeout_s=0.2), tracer).explanation == "ok"
    assert [e.name for e in tracer.events if e.kind == "retry"] == ["timeout"]


def test_three_500s_exhausts(fake_server):
    fake_server["script"] = [(500, ERR, {}, 0)] * 3
    with pytest.raises(LLMError, match=r"retries exhausted \(3 attempts\)"):
        _call(_client(fake_server["url"]), Tracer(write=False))
    assert len(fake_server["bodies"]) == 3


def test_400_not_retried(fake_server):
    fake_server["script"] = [(400, ERR, {}, 0)]
    with pytest.raises(LLMError):
        _call(_client(fake_server["url"]), Tracer(write=False))
    assert len(fake_server["bodies"]) == 1


def test_unreachable_not_retried():
    tracer = Tracer(write=False)
    with pytest.raises(LLMUnavailable):
        _call(_client("http://127.0.0.1:9/v1", timeout_s=2), tracer)
    assert not [e for e in tracer.events if e.kind == "retry"]


def test_backoff_schedule():
    assert [backoff_s(i) for i in (1, 2, 3, 4, 5)] == [1, 2, 4, 8, 8]


@pytest.mark.parametrize("retry_after, expected", [(-1.0, 0.0), (float("nan"), 1.0), (float("inf"), 1.0),
                                                   (120.0, 60.0), (2.5, 2.5)])
def test_retry_after_is_clamped(monkeypatch, retry_after, expected):
    """A negative / NaN / infinite Retry-After must never reach time.sleep (ValueError) unclamped."""
    from verdictiq.llm import LLMTransient
    slept: list[float] = []

    def sleep(s):
        if not (s >= 0):  # time.sleep raises on negative and NaN
            raise ValueError("sleep length must be non-negative")
        slept.append(s)
    monkeypatch.setattr("verdictiq.llm.time.sleep", sleep)
    llm = _client("http://127.0.0.1:9")
    calls = iter([LLMTransient("HTTP 429", "rate_limited", retry_after), None])

    def chat(messages, *, model, json_mode, context):
        exc = next(calls)
        if exc is not None:
            raise exc
        return json.dumps({"explanation": "ok"}), 10, 5
    monkeypatch.setattr(llm, "_chat", chat)
    tracer = Tracer(write=False)
    assert _call(llm, tracer).explanation == "ok"
    assert slept == [expected]
