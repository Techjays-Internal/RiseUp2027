"""Disconnect a Gmail account: forget its unfinished ledger rows, then remove it.

Unfinished (pending/failed) emails are forgotten rather than marked done, so if the
same account is connected again its meetings are picked up instead of skipped."""
from standup_copilot.domain.repositories.account_store import AccountStore
from standup_copilot.domain.repositories.ingest_ledger import IngestLedger


class DisconnectAccount:
    def __init__(self, store: AccountStore, ledger: IngestLedger):
        self._store = store
        self._ledger = ledger

    def execute(self, key: str) -> int:
        forgotten = self._ledger.forget_open_prefix(f"{key}:")
        self._store.remove(key)
        return forgotten
