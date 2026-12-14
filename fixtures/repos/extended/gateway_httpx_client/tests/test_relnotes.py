import types

from relnotes import main, webhook
from relnotes.gateway import GatewayClient


class FakeHttp:
    def __init__(self):
        self.calls = []

    def post(self, path, json):
        self.calls.append((path, json))
        return types.SimpleNamespace(raise_for_status=lambda: None, json=lambda: {"generated_text": "Fixed: login"})


def test_build_and_publish(monkeypatch):
    sent = []
    monkeypatch.setattr(webhook.requests, "post", lambda url, json, timeout: sent.append(json) or types.SimpleNamespace(status_code=200))
    http = FakeHttp()
    notes = main.build_notes(["fix login redirect"], GatewayClient(base_url="http://gw", http=http))
    assert notes == "Fixed: login"
    assert http.calls[0][0] == "/v2/generate"
    assert "fix login redirect" in http.calls[0][1]["inputs"]
    assert sent == [{"text": "Fixed: login"}]
