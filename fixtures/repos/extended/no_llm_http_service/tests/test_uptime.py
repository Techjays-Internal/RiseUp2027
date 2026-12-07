import json
import types

from uptime import alerts, checks, cli


def test_cli_alerts_on_down(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    sent = []
    monkeypatch.setattr(checks.requests, "get", lambda url, timeout: types.SimpleNamespace(status_code=200 if "ok" in url else 503))
    monkeypatch.setattr(alerts.requests, "post", lambda url, json, timeout: sent.append(json) or types.SimpleNamespace(status_code=202))
    monkeypatch.setattr(checks.subprocess, "run", lambda cmd, **kw: types.SimpleNamespace(returncode=0))
    assert cli.main(["https://ok.test", "https://bad.test", "db-1"]) == 1
    assert sent == [{"down": ["https://bad.test"]}]
    status = json.loads((tmp_path / "status.json").read_text())
    assert [s["up"] for s in status] == [True, False, True]
