"""Port: the set of connected accounts and their health."""
from abc import ABC, abstractmethod
from datetime import datetime

from standup_copilot.domain.entities.account import Account


class AccountStore(ABC):
    @abstractmethod
    def list(self) -> list[Account]:
        """All accounts, sorted by email."""

    @abstractmethod
    def get(self, key: str) -> Account | None: ...

    @abstractmethod
    def mark_ok(self, key: str, fetched_at: datetime) -> None:
        """Status ok, error cleared, last_fetched set. Unknown key: no-op."""

    @abstractmethod
    def mark_needs_sign_in(self, key: str, error: str) -> None:
        """Status needs_sign_in with error; last_fetched kept. Unknown key: no-op."""

    @abstractmethod
    def mark_error(self, key: str, error: str) -> None:
        """Set last_error only; status and last_fetched kept. Unknown key: no-op."""

    @abstractmethod
    def remove(self, key: str) -> None:
        """Unknown key: no-op."""
