import pytest

from standup_copilot.data.repositories.in_memory_settings_store import InMemorySettingsStore
from tests.contracts.settings_store_contract import SettingsStoreContract


class TestInMemorySettingsStore(SettingsStoreContract):
    @pytest.fixture
    def store(self):
        return InMemorySettingsStore()
