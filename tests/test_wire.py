"""The subAPI transport against a mock gateway: retries and timeouts."""

import httpx
import pytest

from agent import errors, llm, wire
from agent.llm import ModelError, SubApiModel

OK = {"choices": [{"message": {"content": "hello"}, "finish_reason": "stop"}]}


@pytest.fixture
def gateway(monkeypatch):
    """Plays replies in order (classes are raised); records waits."""
    monkeypatch.delenv("SUBAPI_TIMEOUT_S", raising=False)
    state = {"requests": 0, "waits": []}
    monkeypatch.setattr(wire.time, "sleep", state["waits"].append)

    def run(*replies):
        def handler(request):
            reply = replies[state["requests"]]
            state["requests"] += 1
            if isinstance(reply, type):
                raise reply("scripted failure", request=request)
            return reply

        model = SubApiModel(transport=httpx.MockTransport(handler))
        return model.respond("sys", [{"role": "user", "content": "hi"}], [])

    return run, state


def test_model_error_is_shared_and_still_importable_from_llm():
    assert llm.ModelError is errors.ModelError


@pytest.mark.parametrize(
    ("first", "wait"),
    [
        (httpx.Response(502), 2.0),
        (httpx.Response(429, headers={"Retry-After": "2"}), 2.0),
        (httpx.Response(503, headers={"Retry-After": "7"}), 7.0),
        (httpx.Response(503, headers={"Retry-After": "soon"}), 2.0),
        (httpx.ConnectError, 2.0),
        (httpx.ConnectTimeout, 2.0),
    ],
)
def test_busy_or_unreachable_gateway_is_retried_once(gateway, caplog, first, wait):
    run, state = gateway
    assert run(first, httpx.Response(200, json=OK)).blocks[0]["text"] == "hello"
    assert state == {"requests": 2, "waits": [wait]}
    assert "ERROR" not in caplog.text


@pytest.mark.parametrize(
    ("replies", "message", "requests"),
    [
        ((httpx.Response(502), httpx.Response(503)), "subAPI error 503", 2),
        ((httpx.ConnectError, httpx.ConnectError), "is `npm start` running", 2),
        ((httpx.Response(400, json={"error": {"code": "bad"}}),), "subAPI error 400 bad", 1),
        ((httpx.Response(429, headers={"Retry-After": "31"}),), "retry after 31s", 1),
        ((httpx.ReadTimeout,), "did not answer within 180 s", 1),
        ((httpx.PoolTimeout,), "subAPI request failed: PoolTimeout", 1),
        ((httpx.RemoteProtocolError,), "subAPI request failed: RemoteProtocolError", 1),
    ],
)
def test_gives_up_with_a_reason(gateway, replies, message, requests):
    run, state = gateway
    with pytest.raises(ModelError, match=message) as caught:
        run(*replies, httpx.Response(200, json=OK))
    assert state["requests"] == requests and len(state["waits"]) == requests - 1
    assert ("npm start" in str(caught.value)) == (replies[0] is httpx.ConnectError)


@pytest.mark.parametrize(("env", "read"), [(None, 180.0), ("60", 60.0)])
def test_connect_and_read_timeouts_are_split(monkeypatch, env, read):
    monkeypatch.delenv("SUBAPI_TIMEOUT_S", raising=False)
    if env:
        monkeypatch.setenv("SUBAPI_TIMEOUT_S", env)
    timeout = SubApiModel().client.timeout
    assert timeout.connect == 5.0 and timeout.read == read
