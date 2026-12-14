import json

import httpx
import openai
import pytest

from support_resolver.harness.retry import call_with_retries, is_transient
from support_resolver.trace.tracer import Tracer


def _conn_err():
    return openai.APIConnectionError(request=httpx.Request("POST", "http://x"))


def test_retries_transient_then_succeeds(tmp_path):
    tracer = Tracer("r", tmp_path)
    calls, waits = [], []

    def fn():
        calls.append(1)
        if len(calls) < 3:
            raise _conn_err()
        return "ok"

    assert call_with_retries(fn, tracer=tracer, step=1, retries=2, backoff=(1.0, 2.0), sleep=waits.append) == "ok"
    assert waits == [1.0, 2.0]
    events = [json.loads(line) for line in tracer.path.read_text().splitlines()]
    assert [e["type"] for e in events] == ["model_retry", "model_retry"]
    assert events[0]["step"] == 1 and events[0]["attempt"] == 1 and events[0]["wait_s"] == 1.0


def test_non_transient_not_retried(tmp_path):
    with pytest.raises(ValueError):
        call_with_retries(lambda: (_ for _ in ()).throw(ValueError("bad")), tracer=Tracer("r", tmp_path),
                          step=1, retries=2, backoff=(1.0,), sleep=lambda s: None)


def test_gives_up_after_retries(tmp_path):
    def fn():
        raise _conn_err()

    with pytest.raises(openai.APIConnectionError):
        call_with_retries(fn, tracer=Tracer("r", tmp_path), step=1, retries=2, backoff=(1.0, 2.0),
                          sleep=lambda s: None)


def test_backoff_reuses_last_value(tmp_path):
    waits = []

    def fn():
        raise _conn_err()

    with pytest.raises(openai.APIConnectionError):
        call_with_retries(fn, tracer=Tracer("r", tmp_path), step=1, retries=3, backoff=(1.0,), sleep=waits.append)
    assert waits == [1.0, 1.0, 1.0]


def test_is_transient():
    req = httpx.Request("POST", "http://x")
    resp = lambda code: httpx.Response(code, request=req)  # noqa: E731
    assert is_transient(openai.RateLimitError("r", response=resp(429), body=None))
    assert is_transient(openai.APIStatusError("s", response=resp(503), body=None))
    assert not is_transient(openai.BadRequestError("b", response=resp(400), body=None))
    assert not is_transient(ValueError("x"))
