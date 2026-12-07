from standup_copilot.data.google.credentials import GoogleAuthError
from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.data.google.legacy_migration import LegacyMigration
from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from standup_copilot.domain.rules.accounts import account_key


class _Creds:
    def to_json(self):
        return '{"token": "legacy"}'


def _setup(tmp_path, load):
    legacy = tmp_path / "google_token.json"
    legacy.write_text("legacy")
    store = FileAccountStore(tmp_path / "accounts")
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "", None, None, "done", "", False)
    migration = LegacyMigration(
        legacy, tmp_path / "credentials.json", store, ledger,
        profile_email=lambda c: "me@x.com", load_credentials=load,
    )
    return migration, legacy, store, ledger


def test_valid_legacy_token_migrates_account_and_ledger(tmp_path):
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())
    migration.run()
    key = account_key("me@x.com")
    assert [a.key for a in store.list()] == [key]
    assert store.token_path(key).read_text() == '{"token": "legacy"}'
    assert ledger.get(f"{key}:m1") is not None and ledger.get("m1") is None
    assert not legacy.exists()
    assert (tmp_path / "google_token.json.migrated").exists()


def test_expired_legacy_token_migrates_nothing(tmp_path):
    def load(p):
        raise GoogleAuthError("expired")

    migration, legacy, store, ledger = _setup(tmp_path, load)
    migration.run()
    assert store.list() == []
    assert ledger.get("m1") is not None
    assert legacy.exists()


def test_after_connect_prefixes_bare_ids_to_first_connected_account(tmp_path):
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())
    key = store.put("other@x.com", "{}").key
    migration.after_connect(key)
    assert ledger.get(f"{key}:m1") is not None
    assert not legacy.exists()
    assert (tmp_path / "google_token.json.migrated").exists()


def test_run_is_noop_when_accounts_exist(tmp_path):
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())
    store.put("other@x.com", "{}")
    migration.run()
    assert [a.email for a in store.list()] == ["other@x.com"]
    assert ledger.get("m1") is not None
    assert legacy.exists()


def test_run_leaves_legacy_token_when_profile_lookup_fails(tmp_path):
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())

    def boom(c):
        raise RuntimeError("gmail down")

    migration._profile_email = boom
    migration.run()
    assert store.list() == []
    assert legacy.exists()
    assert ledger.get("m1") is not None


def test_after_connect_without_bare_ids_keeps_legacy_file(tmp_path):
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())
    key = store.put("other@x.com", "{}").key
    migration.after_connect(key)  # prefixes m1
    migration.after_connect("zzz")  # nothing bare left
    assert not legacy.exists()
    legacy.write_text("legacy")
    migration.after_connect("zzz")
    assert legacy.exists()


def test_retire_ignores_token_already_retired_by_another_process(tmp_path, monkeypatch):
    """is_file() passed, but another process renamed the token before we did."""
    from pathlib import Path
    migration, legacy, store, ledger = _setup(tmp_path, lambda p: _Creds())
    real_rename = Path.rename

    def racing_rename(self, target):
        real_rename(self, target)  # the other process wins the race...
        raise FileNotFoundError(str(self))  # ...so ours finds nothing to move

    monkeypatch.setattr(Path, "rename", racing_rename)
    migration.run()  # must not raise
    key = account_key("me@x.com")
    assert ledger.get(f"{key}:m1") is not None
    assert (tmp_path / "google_token.json.migrated").exists()
