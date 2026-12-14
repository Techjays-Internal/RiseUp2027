"""Shared contract: every SettingsStore implementation must pass this (LSP)."""
import pytest

from standup_copilot.domain.repositories.settings_store import SettingsStore


class SettingsStoreContract:
    @pytest.fixture
    def store(self) -> SettingsStore:
        raise NotImplementedError("subclasses must provide a store fixture")

    def test_unset_is_empty(self, store):
        assert store.get("OPENAI_MODEL") == ""

    def test_save_then_get(self, store):
        store.save({"OPENAI_MODEL": "claude", "OPENAI_BASE_URL": "http://h:1/v1"})
        assert store.get("OPENAI_MODEL") == "claude"
        assert store.get("OPENAI_BASE_URL") == "http://h:1/v1"

    def test_values_are_stripped(self, store):
        store.save({"OPENAI_MODEL": "  claude \n"})
        assert store.get("OPENAI_MODEL") == "claude"

    def test_empty_value_removes(self, store):
        store.save({"INGEST_TITLE_FILTER": "standup"})
        store.save({"INGEST_TITLE_FILTER": "  "})
        assert store.get("INGEST_TITLE_FILTER") == ""

    def test_other_names_untouched(self, store):
        store.save({"A_ONE": "1", "B_TWO": "2"})
        store.save({"A_ONE": "x"})
        assert store.get("B_TWO") == "2" and store.get("A_ONE") == "x"

    def test_overwrite(self, store):
        store.save({"OPENAI_MODEL": "a"})
        store.save({"OPENAI_MODEL": "b"})
        assert store.get("OPENAI_MODEL") == "b"

    def test_value_with_spaces_and_symbols_round_trips(self, store):
        store.save({"INGEST_TITLE_FILTER": "standup, Weekly #sync = 'x'"})
        assert store.get("INGEST_TITLE_FILTER") == "standup, Weekly #sync = 'x'"
