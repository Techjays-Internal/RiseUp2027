"""Shared contract: every AccountStore implementation must pass this (LSP).

Subclasses provide ``store`` and ``seed``. ``seed(account)`` puts an account into the
store; the contract always seeds with ``key == account_key(email)`` so stores that only
accept an email (+ token) can satisfy it.
"""
from datetime import datetime, timezone

import pytest

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.repositories.account_store import AccountStore
from standup_copilot.domain.rules.accounts import account_key

T1 = datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 6, 9, 0, tzinfo=timezone.utc)


def acct(email: str, **kw) -> Account:
    return Account(key=account_key(email), email=email, **kw)


class AccountStoreContract:
    @pytest.fixture
    def store(self) -> AccountStore:
        raise NotImplementedError("subclasses must provide a store fixture")

    @pytest.fixture
    def seed(self, store):
        raise NotImplementedError("subclasses must provide a seed(account) fixture")

    def test_list_sorted_by_email(self, store, seed):
        for e in ("zed@x.com", "amy@x.com", "mid@x.com"):
            seed(acct(e))
        assert [a.email for a in store.list()] == ["amy@x.com", "mid@x.com", "zed@x.com"]

    def test_get(self, store, seed):
        seed(acct("amy@x.com"))
        got = store.get(account_key("amy@x.com"))
        assert got is not None and got.email == "amy@x.com"
        assert store.get("nope") is None

    def test_mark_ok_sets_fetched_and_clears_error(self, store, seed):
        k = account_key("amy@x.com")
        seed(acct("amy@x.com"))
        store.mark_needs_sign_in(k, "expired")
        store.mark_ok(k, T1)
        got = store.get(k)
        assert (got.status, got.last_error, got.last_fetched) == ("ok", "", T1)

    def test_mark_needs_sign_in_keeps_last_fetched(self, store, seed):
        k = account_key("amy@x.com")
        seed(acct("amy@x.com"))
        store.mark_ok(k, T2)
        store.mark_needs_sign_in(k, "token revoked")
        got = store.get(k)
        assert (got.status, got.last_error, got.last_fetched) == (
            "needs_sign_in", "token revoked", T2)

    def test_mark_error_keeps_status_and_last_fetched(self, store, seed):
        k = account_key("amy@x.com")
        seed(acct("amy@x.com"))
        store.mark_ok(k, T2)
        store.mark_error(k, "OSError: net")
        got = store.get(k)
        assert (got.status, got.last_error, got.last_fetched) == ("ok", "OSError: net", T2)

    def test_remove(self, store, seed):
        seed(acct("amy@x.com"))
        seed(acct("bob@x.com"))
        store.remove(account_key("amy@x.com"))
        assert [a.email for a in store.list()] == ["bob@x.com"]

    def test_remove_unknown_is_noop(self, store, seed):
        seed(acct("amy@x.com"))
        store.remove("nope")
        assert len(store.list()) == 1

    def test_mark_unknown_key_is_noop(self, store, seed):
        store.mark_ok("nope", T1)
        store.mark_needs_sign_in("nope", "x")
        store.mark_error("nope", "x")
        assert store.list() == [] and store.get("nope") is None
