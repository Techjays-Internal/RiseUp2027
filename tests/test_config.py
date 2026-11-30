from discovery.config import load_settings


def test_defaults_point_at_subapi(tmp_path, monkeypatch):
    for k in ["OPENAI_BASE_URL", "OPENAI_API_KEY", "MODEL"]:
        monkeypatch.delenv(k, raising=False)
    s = load_settings(env_file=tmp_path / "missing.env")
    assert s.openai_base_url == "http://127.0.0.1:8787/v1"
    assert s.openai_api_key == "local-dev"
    assert s.model == "claude/sonnet"


def test_env_file_overrides(tmp_path, monkeypatch):
    for k in ["MODEL", "MAX_RESEARCH_STEPS"]:
        monkeypatch.delenv(k, raising=False)
    (tmp_path / ".env").write_text("MODEL=claude/haiku\nMAX_RESEARCH_STEPS=3\n")
    s = load_settings(env_file=tmp_path / ".env")
    assert s.model == "claude/haiku" and s.max_research_steps == 3
