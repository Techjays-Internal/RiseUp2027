"""Disconnect a Gmail account: settle its open ledger rows, then remove it."""
from standup_copilot.domain.repositories.account_store import AccountStore
from standup_copilot.domain.repositories.ingest_ledger import IngestLedger

_DETAIL = "account disconnected"


class DisconnectAccount:
    def __init__(self, store: AccountStore, ledger: IngestLedger):
        self._store = store
        self._ledger = ledger

    def execute(self, key: str) -> int:
        settled = self._ledger.settle_prefix(f"{key}:", _DETAIL)
        self._store.remove(key)
        return settled
