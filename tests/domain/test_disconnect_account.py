from datetime import date

from standup_copilot.data.repositories.in_memory_account_store import InMemoryAccountStore
from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.usecases.disconnect_account import DisconnectAccount


def test_disconnect_settles_open_rows_then_removes_account():
    store, ledger = InMemoryAccountStore(), InMemoryIngestLedger()
    store.add(Account(key="aaa", email="a@x.com"))
    store.add(Account(key="bbb", email="b@x.com"))
    ledger.record("aaa:1", "", None, None, "pending", "", False)
    ledger.record("aaa:2", "", None, None, "failed", "boom", True)
    ledger.record("bbb:1", "", None, None, "pending", "", False)

    settled = DisconnectAccount(store, ledger).execute("aaa")

    assert settled == 2
    assert ledger.get("aaa:1").status == "done"
    assert ledger.get("aaa:1").detail == "account disconnected"
    assert ledger.get("bbb:1").status == "pending"
    assert [a.key for a in store.list()] == ["bbb"]
