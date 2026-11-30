import pytest

from support_resolver.config import load_settings


def _clear_env(monkeypatch):
    for var in ("OPENAI_BASE_URL", "OPENAI_API_KEY", "MODEL"):
        monkeypatch.delenv(var, raising=False)


def test_load_settings_reads_env_file(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text(
        "OPENAI_BASE_URL=http://127.0.0.1:8787/v1\nOPENAI_API_KEY=local-dev\nMODEL=claude/sonnet\n"
    )
    s = load_settings(str(env))
    assert s.base_url == "http://127.0.0.1:8787/v1"
    assert s.api_key == "local-dev"
    assert s.model == "claude/sonnet"
    assert s.timeout == 150.0
    assert s.max_steps == 10


def test_load_settings_missing_var_names_it(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\n")
    with pytest.raises(ValueError, match="MODEL"):
        load_settings(str(env))
