from datetime import date, datetime, timedelta, timezone

import pytest

from standup_copilot.data.google.credentials import GoogleAuthError
from standup_copilot.data.google.multi_account_source import MultiAccountTranscriptSource
from standup_copilot.data.repositories.in_memory_account_store import InMemoryAccountStore
from standup_copilot.domain.entities.account import Account
from standup_copilot.domain.entities.meeting_transcript import (
    FetchProblem,
    FetchResult,
    MeetingTranscript,
)
from standup_copilot.domain.repositories.transcript_source import TranscriptSource

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 2)


def _t(mid, mdate, hour=10):
    return MeetingTranscript(
        source_id=mid, meeting_title="T", meeting_date=mdate,
        email_time=datetime(2026, 12, 1, hour, tzinfo=timezone.utc),
        transcript="x", doc_url="https://docs.google.com/document/d/abc",
    )


class FakeSource(TranscriptSource):
    def __init__(self, transcripts=(), problems=(), filtered=(), error=None):
        self.transcripts, self.problems, self.filtered = list(transcripts), list(problems), list(filtered)
        self.error = error
        self.since = None
        self.exclude = None
        self.ids = None

    def fetch_new(self, since, exclude_ids):
        self.since, self.exclude = since, exclude_ids
        if self.error:
            raise self.error
        return FetchResult(transcripts=self.transcripts, problems=self.problems,
                           filtered_ids=self.filtered)

    def fetch_ids(self, ids):
        self.ids = ids
        if self.error:
            raise self.error
        return FetchResult(transcripts=[t for t in self.transcripts if t.source_id in ids],
                           problems=[p for p in self.problems if p.source_id in ids])


def _build(sources, history=lambda p: True, statuses=None):
    store = InMemoryAccountStore()
    for key in sources:
        store.add(Account(key=key, email=f"{key}@x.com", status=(statuses or {}).get(key, "ok")))

    def make(account):
        s = sources[account.key]
        if isinstance(s, Exception):
            raise s
        return s

    return store, MultiAccountTranscriptSource(store, make, history, lambda: TODAY, lambda: NOW)


def test_ids_are_prefixed_per_account():
    a = FakeSource([_t("1", date(2026, 12, 1), 12)],
                   [FetchProblem(source_id="2", meeting_title="", meeting_date=None,
                                 email_time=None, kind="no_access", reason="r")], ["3"])
    b = FakeSource([_t("1", date(2026, 11, 30))], filtered=["4"])
    _, src = _build({"A": a, "B": b})
    r = src.fetch_new(date(2026, 11, 1), set())
    assert [t.source_id for t in r.transcripts] == ["B:1", "A:1"]
    assert [p.source_id for p in r.problems] == ["A:2"]
    assert sorted(r.filtered_ids) == ["A:3", "B:4"]


def test_exclude_ids_are_unprefixed_per_account():
    a, b = FakeSource(), FakeSource()
    _, src = _build({"A": a, "B": b})
    src.fetch_new(date(2026, 11, 1), {"A:1", "B:2", "junk"})
    assert a.exclude == {"1"} and b.exclude == {"2"}


def test_fetch_ids_routes_by_prefix():
    a = FakeSource([_t("1", date(2026, 12, 1))])
    b = FakeSource([_t("2", date(2026, 12, 1))])
    _, src = _build({"A": a, "B": b})
    r = src.fetch_ids({"A:1", "B:2", "Z:9", "bare"})
    assert a.ids == {"1"} and b.ids == {"2"}
    assert sorted(t.source_id for t in r.transcripts) == ["A:1", "B:2"]


def test_new_account_backfills_seven_days():
    a, b = FakeSource(), FakeSource()
    seen = []
    _, src = _build({"A": a, "B": b}, history=lambda p: seen.append(p) or p == "B:")
    since = date(2026, 12, 1)
    src.fetch_new(since, set())
    assert a.since == TODAY - timedelta(days=7)
    assert b.since == since
    assert sorted(seen) == ["A:", "B:"]


def test_auth_error_on_one_account_is_isolated():
    b = FakeSource([_t("1", date(2026, 12, 1))])
    store, src = _build({"A": GoogleAuthError("boom"), "B": b})
    r = src.fetch_new(date(2026, 12, 1), set())
    assert [t.source_id for t in r.transcripts] == ["B:1"]
    assert store.get("A").status == "needs_sign_in"
    assert store.get("B").status == "ok" and store.get("B").last_fetched == NOW


def test_auth_error_in_fetch_is_isolated():
    b = FakeSource([_t("1", date(2026, 12, 1))])
    store, src = _build({"A": FakeSource(error=GoogleAuthError("boom")), "B": b})
    r = src.fetch_new(date(2026, 12, 1), set())
    assert len(r.transcripts) == 1
    assert store.get("A").status == "needs_sign_in"


def test_expired_account_retry_ids_come_back_unavailable():
    store, src = _build({"A": GoogleAuthError("boom")})
    r = src.fetch_ids({"A:1"})
    assert r.problems == [FetchProblem(source_id="A:1", meeting_title="", meeting_date=None,
                                       email_time=None, kind="unavailable",
                                       reason="account sign-in expired")]
    assert store.get("A").status == "needs_sign_in"


def test_fetch_ids_non_auth_error_is_unavailable_unless_all_fail():
    b = FakeSource([_t("2", date(2026, 12, 1))])
    _, src = _build({"A": FakeSource(error=OSError("net")), "B": b})
    r = src.fetch_ids({"A:1", "B:2"})
    assert [t.source_id for t in r.transcripts] == ["B:2"]
    assert r.problems[0].source_id == "A:1" and r.problems[0].kind == "unavailable"
    assert r.problems[0].reason == "OSError: net"
    _, src = _build({"A": FakeSource(error=OSError("net"))})
    with pytest.raises(OSError):
        src.fetch_ids({"A:1"})


def test_needs_sign_in_account_is_retried_and_recovers():
    a = FakeSource([_t("1", date(2026, 12, 1))])
    store, src = _build({"A": a}, statuses={"A": "needs_sign_in"})
    r = src.fetch_new(date(2026, 12, 1), set())
    assert len(r.transcripts) == 1
    assert store.get("A").status == "ok"


def test_all_accounts_fail_auth_raises():
    _, src = _build({"A": GoogleAuthError("a"), "B": FakeSource(error=GoogleAuthError("b"))})
    with pytest.raises(GoogleAuthError):
        src.fetch_new(date(2026, 12, 1), set())


def test_no_accounts_raises_with_connect_message():
    _, src = _build({})
    with pytest.raises(GoogleAuthError, match="No Gmail account connected; connect one in the web page"):
        src.fetch_new(date(2026, 12, 1), set())
    with pytest.raises(GoogleAuthError, match="No Gmail account connected"):
        src.fetch_ids({"A:1"})


def test_non_auth_error_on_one_account_is_isolated():
    b = FakeSource([_t("1", date(2026, 12, 1))])
    store, src = _build({"A": FakeSource(error=OSError("net")), "B": b})
    r = src.fetch_new(date(2026, 12, 1), set())
    assert [t.source_id for t in r.transcripts] == ["B:1"]
    assert store.get("A").status == "ok" and store.get("A").last_fetched is None
    assert store.get("A").last_error == "OSError: net"
    assert store.get("B").last_fetched == NOW


def test_all_accounts_raising_non_auth_reraises_first():
    _, src = _build({"A": FakeSource(error=OSError("first")), "B": FakeSource(error=ValueError("2"))})
    with pytest.raises(OSError, match="first"):
        src.fetch_new(date(2026, 12, 1), set())


@pytest.mark.parametrize("order", [("A", "B"), ("B", "A")])
def test_mixed_all_fail_raises_non_auth_error(order):
    srcs = {order[0]: GoogleAuthError("auth"), order[1]: FakeSource(error=OSError("net"))}
    _, src = _build(srcs)
    with pytest.raises(OSError, match="net"):
        src.fetch_new(date(2026, 12, 1), set())


def test_new_account_with_older_since_keeps_since():
    a = FakeSource()
    _, src = _build({"A": a}, history=lambda p: False)
    since = TODAY - timedelta(days=30)
    src.fetch_new(since, set())
    assert a.since == since


def test_fetch_ids_mixed_auth_and_non_auth_failures_do_not_raise():
    _, src = _build({"A": GoogleAuthError("auth"), "B": FakeSource(error=OSError("net"))})
    r = src.fetch_ids({"A:1", "B:2"})
    assert {(p.source_id, p.kind) for p in r.problems} == {
        ("A:1", "unavailable"), ("B:2", "unavailable")}


def test_lagging_account_fetches_from_its_own_last_fetched():
    """B was needs_sign_in for days while A advanced the global since: B must not lose the gap."""
    a, b = FakeSource(), FakeSource()
    store = InMemoryAccountStore()
    store.add(Account(key="A", email="a@x.com", last_fetched=NOW))
    b_last = NOW - timedelta(days=10)
    store.add(Account(key="B", email="b@x.com", status="needs_sign_in", last_fetched=b_last))
    src = MultiAccountTranscriptSource(store, lambda acc: {"A": a, "B": b}[acc.key],
                                       lambda p: True, lambda: TODAY, lambda: NOW)
    since = date(2026, 12, 1)
    src.fetch_new(since, set())
    assert a.since == since
    assert b.since == b_last.date()


def test_last_fetched_later_than_since_keeps_since():
    a = FakeSource()
    store = InMemoryAccountStore()
    store.add(Account(key="A", email="a@x.com", last_fetched=NOW))
    src = MultiAccountTranscriptSource(store, lambda acc: a, lambda p: True,
                                       lambda: TODAY, lambda: NOW)
    since = date(2026, 11, 20)
    src.fetch_new(since, set())
    assert a.since == since
