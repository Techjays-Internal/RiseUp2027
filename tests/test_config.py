"""Config: per-role model overrides fall back to LLM_MODEL."""

import importlib

from gst_recon import config


def test_role_falls_back_to_default_model(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "openai:base-model")
    monkeypatch.delenv("LLM_MODEL_CRITIC", raising=False)
    importlib.reload(config)
    assert config.model_for("critic") == "openai:base-model"
    assert config.model_for() == "openai:base-model"


def test_role_override_wins(monkeypatch):
    monkeypatch.setenv("LLM_MODEL_CRITIC", "openai:critic-model")
    assert config.model_for("critic") == "openai:critic-model"


def test_price_lookup_and_cost(monkeypatch):
    monkeypatch.delenv("LLM_PRICE_PER_MTOK", raising=False)
    assert config.price_for("openai:claude/haiku") == (0.10, 0.50)
    assert config.price_for("openai:claude") == config.PRICES_PER_MTOK["sonnet"]
    assert config.price_for("openai:some-unknown-model") == config.PRICES_PER_MTOK["opus"]  # unknown: safe side
    assert config.cost_usd("openai:claude-sonnet-5-5", 1_000_000, 100_000) == 2.0 + 1.0


def test_price_override_from_env(monkeypatch):
    monkeypatch.setenv("LLM_PRICE_PER_MTOK", "1.5,7")
    assert config.price_for("openai:claude") == (1.5, 7.0)
