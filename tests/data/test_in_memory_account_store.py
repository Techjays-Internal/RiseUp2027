import pytest

from standup_copilot.data.repositories.in_memory_account_store import InMemoryAccountStore
from tests.contracts.account_store_contract import AccountStoreContract


class TestInMemoryAccountStore(AccountStoreContract):
    @pytest.fixture
    def store(self):
        return InMemoryAccountStore()

    @pytest.fixture
    def seed(self, store):
        return store.add
