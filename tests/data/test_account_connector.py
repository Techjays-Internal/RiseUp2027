import pytest

from standup_copilot.data.google.account_connector import ConnectError, GoogleAccountConnector
from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.data.repositories.in_memory_ingest_ledger import InMemoryIngestLedger
from standup_copilot.data.google.legacy_migration import LegacyMigration


class _Creds:
    def __init__(self, text="tok"):
        self._text = text

    def to_json(self):
        return self._text


def _build(tmp_path, run_flow, profile_email, with_file=True):
    cred_file = tmp_path / "credentials.json"
    if with_file:
        cred_file.write_text("{}")
    store = FileAccountStore(tmp_path / "accounts")
    ledger = InMemoryIngestLedger()
    migration = LegacyMigration(
        tmp_path / "google_token.json", cred_file, store, ledger,
        profile_email=profile_email, load_credentials=lambda p: _Creds(),
    )
    return GoogleAccountConnector(cred_file, store, migration, run_flow, profile_email), store, ledger


def test_connect_saves_account_gmail_reports_not_typed_hint(tmp_path):
    connector, store, _ = _build(tmp_path, lambda f, h: _Creds(), lambda c: "b@x.com")
    account = connector.connect("a@x.com")
    assert account.email == "b@x.com"
    assert [a.email for a in store.list()] == ["b@x.com"]


def test_reconnect_replaces_token(tmp_path):
    tokens = iter(["one", "two"])
    connector, store, _ = _build(tmp_path, lambda f, h: _Creds(next(tokens)), lambda c: "b@x.com")
    connector.connect("")
    account = connector.connect("")
    assert len(store.list()) == 1
    assert store.token_path(account.key).read_text() == "two"


def test_flow_error_raises_connect_error_and_stores_nothing(tmp_path):
    def flow(f, h):
        raise RuntimeError("access_denied: blocked by admin")

    connector, store, _ = _build(tmp_path, flow, lambda c: "b@x.com")
    with pytest.raises(ConnectError, match="access_denied"):
        connector.connect("a@x.com")
    assert store.list() == []


def test_profile_error_raises_connect_error(tmp_path):
    def profile(c):
        raise RuntimeError("profile down")

    connector, store, _ = _build(tmp_path, lambda f, h: _Creds(), profile)
    with pytest.raises(ConnectError, match="profile down"):
        connector.connect("")
    assert store.list() == []


def test_missing_credentials_file_raises_connect_error(tmp_path):
    connector, _, _ = _build(tmp_path, lambda f, h: _Creds(), lambda c: "b@x.com", with_file=False)
    with pytest.raises(ConnectError, match="Connect your Gmail accounts"):
        connector.connect("")


def test_connect_passes_login_hint_to_flow(tmp_path):
    seen = []

    def flow(f, h):
        seen.append((f, h))
        return _Creds()

    connector, _, _ = _build(tmp_path, flow, lambda c: "b@x.com")
    connector.connect("a@x.com")
    assert seen == [(tmp_path / "credentials.json", "a@x.com")]


def test_connect_migrates_valid_legacy_token_before_connecting_another_account(tmp_path):
    emails = {"legacy": "a@x.com", "new": "b@x.com"}

    class _C(_Creds):
        pass

    cred_file = tmp_path / "credentials.json"
    cred_file.write_text("{}")
    legacy = tmp_path / "google_token.json"
    legacy.write_text("legacy")
    store = FileAccountStore(tmp_path / "accounts")
    ledger = InMemoryIngestLedger()
    ledger.record("m1", "", None, None, "done", "", False)
    profile = lambda c: emails[c.to_json()]  # noqa: E731
    migration = LegacyMigration(legacy, cred_file, store, ledger, profile,
                                load_credentials=lambda p: _Creds("legacy"))
    connector = GoogleAccountConnector(cred_file, store, migration,
                                       lambda f, h: _Creds("new"), profile)

    connector.connect("b@x.com")

    assert [a.email for a in store.list()] == ["a@x.com", "b@x.com"]
    from standup_copilot.domain.rules.accounts import account_key
    assert ledger.get(f"{account_key('a@x.com')}:m1") is not None
    assert not legacy.exists()
