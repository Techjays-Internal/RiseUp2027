from datetime import datetime, timedelta, timezone

import pytest

from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.rules.accounts import account_key, join_source_id, split_source_id


def test_account_key_is_stable_and_case_insensitive():
    k = account_key(" You@Gmail.com ")
    assert k == account_key("you@gmail.com")
    assert len(k) == 12
    assert all(c in "0123456789abcdef" for c in k)
    assert k != account_key("other@gmail.com")


def test_split_and_join_source_id():
    assert split_source_id("abc123def456:18c9") == ("abc123def456", "18c9")
    assert split_source_id("18c9") == ("", "18c9")
    assert join_source_id(*split_source_id("abc123def456:18c9")) == "abc123def456:18c9"


def test_account_defaults_and_utc_normalisation():
    a = Account(key="k", email="a@b.com")
    assert (a.status, a.last_error, a.last_fetched) == ("ok", "", None)
    ist = timezone(timedelta(hours=5, minutes=30))
    b = Account(key="k", email="a@b.com", last_fetched=datetime(2026, 1, 5, 14, 30, tzinfo=ist))
    assert b.last_fetched == datetime(2026, 1, 5, 9, 0, tzinfo=timezone.utc)
    assert b.last_fetched.utcoffset() == timedelta(0)


def test_account_rejects_naive_datetime():
    with pytest.raises(ValueError):
        Account(key="k", email="a@b.com", last_fetched=datetime(2026, 1, 5))
