import types

from summariser import gateway, notify
from summariser.app import summarise


def test_summarise_posts_to_gateway_and_webhook(monkeypatch):
    calls = []

    def fake_post(url, **kw):
        calls.append((url, kw))
        if url.endswith("/v1/generate"):
            return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"text": " short. "})
        return types.SimpleNamespace(status_code=204)

    monkeypatch.setattr(gateway.httpx, "post", fake_post)
    monkeypatch.setattr(notify.httpx, "post", fake_post)
    monkeypatch.setenv("GATEWAY_TOKEN", "test")
    assert summarise("some long text") == "short."
    assert calls[0][0].endswith("/v1/generate")
    assert "some long text" in calls[0][1]["json"]["prompt"]
    assert calls[1][1]["json"] == {"summary": "short."}


def test_prompt_is_plain_text():
    assert "{text}" in gateway.PROMPT
