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
