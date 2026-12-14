"""di settings: .env persistence, process env kept in sync, gateway check wiring."""
import os
import stat

import pytest

from standup_copilot.presentation import di


@pytest.fixture
def envfile(tmp_path, monkeypatch):
    path = tmp_path / ".env"
    monkeypatch.setenv("STANDUP_ENV_FILE", str(path))
    for name in di.SETTING_NAMES:  # registered so monkeypatch restores them
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    monkeypatch.setattr(di, "load_dotenv", lambda *a, **k: None)
    return path


def test_save_writes_env_file_and_process_env(envfile):
    di.save_settings({"OPENAI_BASE_URL": "http://gw:9/v1", "OPENAI_MODEL": "m1",
                      "STANDUP_ENGINE": "raw", "INGEST_TITLE_FILTER": ""})
    text = envfile.read_text()
    assert 'OPENAI_BASE_URL="http://gw:9/v1"' in text and "INGEST_TITLE_FILTER" not in text
    assert stat.S_IMODE(envfile.stat().st_mode) == 0o600
    assert os.environ["OPENAI_MODEL"] == "m1"
    assert di.default_engine() == "raw"


def test_blank_value_unsets_in_process(envfile, monkeypatch):
    monkeypatch.setenv("INGEST_TITLE_FILTER", "standup")
    di.save_settings({"INGEST_TITLE_FILTER": " "})
    assert "INGEST_TITLE_FILTER" not in os.environ


def test_load_never_returns_api_key(envfile):
    di.save_settings({"OPENAI_API_KEY": "sk-secret", "OPENAI_MODEL": "m"})
    loaded = di.load_settings()
    assert "OPENAI_API_KEY" not in loaded and "sk-secret" not in loaded.values()
    assert loaded["api_key_set"] and loaded["OPENAI_MODEL"] == "m"


def test_load_without_key_reports_unset(envfile):
    assert di.load_settings()["api_key_set"] == ""


@pytest.mark.parametrize("bad", [{"PATH": "/x"}, {"STANDUP_ENGINE": "nope"}])
def test_save_rejects_unknown_names_and_engines(envfile, bad):
    with pytest.raises(ValueError):
        di.save_settings(bad)
    assert not envfile.exists()


def test_default_engine_falls_back(envfile, monkeypatch):
    assert di.default_engine() == "langgraph"
    monkeypatch.setenv("STANDUP_ENGINE", "bogus")
    assert di.default_engine() == "langgraph"


def test_check_gateway_uses_current_settings(envfile, monkeypatch):
    seen = {}
    monkeypatch.setattr(di, "ping_gateway",
                        lambda url, key, model: seen.update(url=url, key=key, model=model) or model)
    di.save_settings({"OPENAI_BASE_URL": "http://gw/v1", "OPENAI_API_KEY": "k",
                      "OPENAI_MODEL": "m2"})
    assert di.check_gateway() == "m2"
    assert seen == {"url": "http://gw/v1", "key": "k", "model": "m2"}
