"""Presentation tests call real di wiring: never let it touch the owner's ~/.config."""
import pytest

from standup_copilot.presentation import di


@pytest.fixture(autouse=True)
def _isolated_config_dir(tmp_path, monkeypatch):
    # di resolves the legacy token, credentials and aliases from CONFIG_DIR at call
    # time; pointing it at tmp keeps tests from renaming/refreshing the real token.
    cfg = tmp_path / "isolated-config"
    monkeypatch.setattr(di, "CONFIG_DIR", cfg)
    monkeypatch.setattr(di, "ACCOUNTS_DIR", cfg / "accounts")
    return cfg
