import json
import stat
from datetime import datetime, timezone

import pytest

from standup_copilot.data.google.file_account_store import FileAccountStore
from standup_copilot.domain.rules.accounts import account_key
from tests.contracts.account_store_contract import AccountStoreContract

T1 = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)


class TestFileAccountStore(AccountStoreContract):
    @pytest.fixture
    def store(self, tmp_path):
        return FileAccountStore(tmp_path / "accounts")

    @pytest.fixture
    def seed(self, store):
        return lambda a: store.put(a.email, '{"token": "t"}')


def _mode(p):
    return stat.S_IMODE(p.stat().st_mode)


def test_put_writes_0600_files_in_0700_dir(tmp_path):
    d = tmp_path / "accounts"
    s = FileAccountStore(d)
    acc = s.put("amy@x.com", '{"a": 1}')
    assert acc.key == account_key("amy@x.com") and acc.status == "ok"
    assert _mode(d) == 0o700
    assert _mode(s.token_path(acc.key)) == 0o600
    assert _mode(d / "accounts.json") == 0o600


def test_put_same_email_twice_replaces_token_no_duplicate(tmp_path):
    s = FileAccountStore(tmp_path / "accounts")
    a = s.put("amy@x.com", '{"v": 1}')
    s.mark_ok(a.key, T1)
    s.put("Amy@x.com ", '{"v": 2}')
    assert len(s.list()) == 1
    assert json.loads(s.token_path(a.key).read_text()) == {"v": 2}
    assert s.get(a.key).last_fetched == T1


def test_remove_revokes_then_deletes(tmp_path):
    seen = []
    s = FileAccountStore(tmp_path / "accounts", revoke=seen.append)
    a = s.put("amy@x.com", '{"v": 1}')
    s.remove(a.key)
    assert seen == ['{"v": 1}']
    assert not s.token_path(a.key).exists() and s.get(a.key) is None


def test_remove_when_revoke_raises_still_deletes(tmp_path):
    def boom(_):
        raise RuntimeError("net")

    s = FileAccountStore(tmp_path / "accounts", revoke=boom)
    a = s.put("amy@x.com", "{}")
    s.remove(a.key)
    assert not s.token_path(a.key).exists() and s.list() == []


def test_remove_missing_token_file_skips_revoke_but_removes_entry(tmp_path):
    seen = []
    s = FileAccountStore(tmp_path / "accounts", revoke=seen.append)
    a = s.put("amy@x.com", "{}")
    s.token_path(a.key).unlink()
    s.remove(a.key)
    assert seen == [] and s.list() == []


def test_index_survives_new_instance(tmp_path):
    d = tmp_path / "accounts"
    s = FileAccountStore(d)
    a = s.put("amy@x.com", "{}")
    s.mark_needs_sign_in(a.key, "expired")
    got = FileAccountStore(d).get(a.key)
    assert (got.email, got.status, got.last_error) == ("amy@x.com", "needs_sign_in", "expired")


def test_corrupt_index_reads_as_empty_not_crash(tmp_path):
    d = tmp_path / "accounts"
    d.mkdir()
    (d / "accounts.json").write_text("{not json")
    s = FileAccountStore(d)
    assert s.list() == [] and s.get("x") is None
    s.put("amy@x.com", "{}")
    assert len(s.list()) == 1
