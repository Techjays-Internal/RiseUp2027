import pytest

from support_resolver.config import load_settings


def _clear_env(monkeypatch):
    for var in (
        "OPENAI_BASE_URL",
        "OPENAI_API_KEY",
        "MODEL",
        "MAX_STEPS",
        "MAX_COST_USD",
        "TOOL_TIMEOUT_S",
        "MODEL_RETRIES",
        "JUDGE_MODEL",
    ):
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


def test_new_settings_defaults(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=claude/sonnet\n")
    s = load_settings(str(env))
    assert (s.max_cost_usd, s.tool_timeout_s, s.model_retries) == (0.50, 10.0, 2)
    assert s.retry_backoff_s == (1.0, 2.0)
    assert s.judge_model == "claude/sonnet"


def test_judge_model_from_env_file(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=claude/haiku\nJUDGE_MODEL=claude/opus\n")
    s = load_settings(str(env))
    assert (s.model, s.judge_model) == ("claude/haiku", "claude/opus")


def test_optional_overrides_from_env_file(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text(
        "OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=m\nMAX_STEPS=6\nMAX_COST_USD=0.2\n"
    )
    s = load_settings(str(env))
    assert s.max_steps == 6 and s.max_cost_usd == 0.2


def test_optional_environment_wins_over_env_file(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    monkeypatch.setenv("TOOL_TIMEOUT_S", "3.5")
    monkeypatch.setenv("MODEL_RETRIES", "0")
    env = tmp_path / ".env"
    env.write_text(
        "OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=m\nTOOL_TIMEOUT_S=9\nMODEL_RETRIES=5\n"
    )
    s = load_settings(str(env))
    assert s.tool_timeout_s == 3.5 and s.model_retries == 0


def test_bad_optional_value_names_it(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=m\nMAX_COST_USD=lots\n")
    with pytest.raises(ValueError, match="MAX_COST_USD"):
        load_settings(str(env))


@pytest.mark.parametrize("var,value", [
    ("MAX_COST_USD", "nan"), ("MAX_COST_USD", "inf"), ("MAX_COST_USD", "0"), ("MAX_COST_USD", "-1"),
    ("TOOL_TIMEOUT_S", "nan"), ("TOOL_TIMEOUT_S", "-inf"), ("TOOL_TIMEOUT_S", "0"),
    ("MAX_STEPS", "0"), ("MAX_STEPS", "-3"), ("MODEL_RETRIES", "-1"),
])
def test_out_of_range_optional_values_rejected(tmp_path, monkeypatch, var, value):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text(f"OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=m\n{var}={value}\n")
    with pytest.raises(ValueError, match=var):
        load_settings(str(env))


def test_boundary_optional_values_accepted(tmp_path, monkeypatch):
    _clear_env(monkeypatch)
    env = tmp_path / ".env"
    env.write_text("OPENAI_BASE_URL=http://x/v1\nOPENAI_API_KEY=k\nMODEL=m\nMAX_STEPS=1\nMODEL_RETRIES=0\n"
                   "MAX_COST_USD=0.01\nTOOL_TIMEOUT_S=0.5\n")
    s = load_settings(str(env))
    assert (s.max_steps, s.model_retries, s.max_cost_usd, s.tool_timeout_s) == (1, 0, 0.01, 0.5)
