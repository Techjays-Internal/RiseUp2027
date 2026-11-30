from types import SimpleNamespace

import pytest

from standup_copilot.data.datasources.llm_client import ping_gateway


class FakeClient:
    def __init__(self, fail=None, **kw):
        self.kw, self.fail, self.sent = kw, fail, []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.sent.append(kw)
        if self.fail:
            raise self.fail
        return SimpleNamespace(model="claude-x")


def test_ping_sends_one_tiny_request():
    made = []
    model = ping_gateway("http://h/v1", "k", "claude",
                         client_factory=lambda **kw: made.append(FakeClient(**kw)) or made[-1])
    c = made[0]
    assert model == "claude-x"
    assert c.kw["base_url"] == "http://h/v1" and c.kw["api_key"] == "k"
    assert c.kw["max_retries"] == 0
    assert c.sent[0]["model"] == "claude" and "max_tokens" not in c.sent[0]


def test_ping_propagates_errors():
    with pytest.raises(ConnectionError):
        ping_gateway("http://h/v1", "", "m",
                     client_factory=lambda **kw: FakeClient(fail=ConnectionError("down"), **kw))
