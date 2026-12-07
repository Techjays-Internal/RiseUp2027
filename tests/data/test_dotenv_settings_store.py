import stat

import pytest

from standup_copilot.data.repositories.dotenv_settings_store import DotenvSettingsStore
from tests.contracts.settings_store_contract import SettingsStoreContract


class TestDotenvSettingsStore(SettingsStoreContract):
    @pytest.fixture
    def store(self, tmp_path):
        return DotenvSettingsStore(tmp_path / ".env")


def test_missing_file_reads_empty_and_save_creates_private_file(tmp_path):
    path = tmp_path / "sub" / ".env"
    store = DotenvSettingsStore(path)
    assert store.get("X") == ""
    store.save({"OPENAI_API_KEY": "secret"})
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_keeps_other_lines_and_comments(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# my gateway\nTOOL_MODE=native\nOPENAI_MODEL=old\n")
    DotenvSettingsStore(path).save({"OPENAI_MODEL": "new", "OPENAI_BASE_URL": "http://h/v1"})
    text = path.read_text()
    assert "# my gateway" in text and "TOOL_MODE=native" in text
    assert "old" not in text
    assert DotenvSettingsStore(path).get("OPENAI_MODEL") == "new"


def test_rejects_invalid_name(tmp_path):
    with pytest.raises(ValueError):
        DotenvSettingsStore(tmp_path / ".env").save({"BAD NAME": "x"})


def test_rejects_newline_in_value(tmp_path):
    with pytest.raises(ValueError):
        DotenvSettingsStore(tmp_path / ".env").save({"OPENAI_MODEL": "a\nEVIL=1"})
