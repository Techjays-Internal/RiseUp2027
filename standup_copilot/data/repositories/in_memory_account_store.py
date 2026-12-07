from datetime import datetime

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.repositories.account_store import AccountStore


class InMemoryAccountStore(AccountStore):
    def __init__(self) -> None:
        self._accounts: dict[str, Account] = {}

    def add(self, account: Account) -> None:
        """Test helper: seed an account."""
        self._accounts[account.key] = account

    def list(self) -> list[Account]:
        return sorted(self._accounts.values(), key=lambda a: a.email)

    def get(self, key: str) -> Account | None:
        return self._accounts.get(key)

    def mark_ok(self, key: str, fetched_at: datetime) -> None:
        a = self._accounts.get(key)
        if a is not None:
            self._accounts[key] = Account(**{**a.model_dump(), "status": "ok",
                                             "last_error": "", "last_fetched": fetched_at})

    def mark_needs_sign_in(self, key: str, error: str) -> None:
        a = self._accounts.get(key)
        if a is not None:
            self._accounts[key] = Account(**{**a.model_dump(), "status": "needs_sign_in",
                                             "last_error": error})

    def mark_error(self, key: str, error: str) -> None:
        a = self._accounts.get(key)
        if a is not None:
            self._accounts[key] = a.model_copy(update={"last_error": error})

    def remove(self, key: str) -> None:
        self._accounts.pop(key, None)
