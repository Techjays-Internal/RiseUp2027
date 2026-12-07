"""Retry tests for the raw loop's model call, with a fake OpenAI client (no network, no LLM)."""
import httpx
import openai
import pytest

from luna import raw_agent


class FakeCompletions:
    """Raises or returns the next scripted item for each create() call."""

    def __init__(self, items):
        self.items = list(items)
        self.calls = 0

    def create(self, **kwargs):
        self.calls += 1
        item = self.items.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class FakeClient:
    def __init__(self, items):
        self.completions = FakeCompletions(items)
        self.chat = self


def _error(status, cls):
    response = httpx.Response(status, headers={"retry-after": "0"}, request=httpx.Request("POST", "http://test"))
    return cls("gateway said no", response=response, body=None)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("luna.harness._sleep", lambda s: None)


def test_gateway_502_is_retried():
    client = FakeClient([_error(502, openai.InternalServerError), "ok"])
    assert raw_agent._complete(client, "claude", [], echo=False) == "ok"
    assert client.completions.calls == 2


def test_502_past_the_retry_limit_is_raised():
    client = FakeClient([_error(502, openai.InternalServerError)] * 3)
    with pytest.raises(openai.InternalServerError):
        raw_agent._complete(client, "claude", [], echo=False, retries=2)
    assert client.completions.calls == 3


def test_500_is_retried_but_400_fails_fast():
    client = FakeClient([_error(500, openai.InternalServerError), "ok"])
    assert raw_agent._complete(client, "claude", [], echo=False) == "ok"
    client = FakeClient([_error(400, openai.BadRequestError), "ok"])
    with pytest.raises(openai.BadRequestError):
        raw_agent._complete(client, "claude", [], echo=False)
    assert client.completions.calls == 1


def test_429_then_502_then_ok():
    client = FakeClient([_error(429, openai.RateLimitError), _error(502, openai.InternalServerError), "ok"])
    assert raw_agent._complete(client, "claude", [], echo=False) == "ok"
