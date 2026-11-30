from pathlib import Path

from agent.config import load_settings


def test_defaults_without_env(monkeypatch, tmp_path):
    for k in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "CRA_MODEL", "CRA_MAX_STEPS", "CRA_APP_DIR"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.chdir(tmp_path)  # no .env here
    s = load_settings()
    assert s.model == "claude"
    assert s.max_steps == 12
    assert s.base_url == "http://127.0.0.1:8787/v1"
    assert s.log_path == s.app_dir / "decisions" / "decisions.jsonl"


def test_env_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("CRA_MODEL", "claude/haiku")
    monkeypatch.setenv("CRA_APP_DIR", str(tmp_path))
    s = load_settings()
    assert s.model == "claude/haiku"
    assert s.app_dir == Path(tmp_path)
