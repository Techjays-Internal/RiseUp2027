import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from support_resolver.web import appdb

NOW = "2026-12-08T10:30:00"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "app.db"
    appdb.init(path)
    return path


def _session(db, cid="C1"):
    return appdb.open_session_for(db, cid, f"{cid}@example.com", "2026-12-08T10:00:00")


def test_open_session_reuses_open_one(db):
    first = _session(db)
    assert first["state"] == "active"
    assert first["thread_id"] == f"web-{first['id']}"
    assert _session(db)["id"] == first["id"]
    appdb.finish_turn(db, first["id"], "closed", NOW)
    assert _session(db)["id"] != first["id"]
    assert appdb.get_session(db, "nope") is None


def test_claim_turn_is_exclusive(db):
    sid = _session(db)["id"]
    assert appdb.claim_turn(db, sid) is True
    assert appdb.claim_turn(db, sid) is False
    assert appdb.get_session(db, sid)["turns"] == 1
    appdb.finish_turn(db, sid, "active", NOW)
    assert appdb.claim_turn(db, sid) is True
    appdb.finish_turn(db, sid, "awaiting_approval", NOW)
    assert appdb.claim_turn(db, sid) is False
    appdb.finish_turn(db, sid, "closed", NOW)
    assert appdb.claim_turn(db, sid) is False


def test_messages(db):
    sid = _session(db)["id"]
    a = appdb.add_message(db, sid, "customer", "hi", "2026-12-08T10:01:00")
    b = appdb.add_message(db, sid, "agent", "hello", "2026-12-08T10:02:00", run_id="r1")
    assert appdb.get_session(db, sid)["last_customer_at"] == "2026-12-08T10:01:00"
    assert [m["id"] for m in appdb.messages_after(db, sid, 0)] == [a, b]
    assert [m["id"] for m in appdb.messages_after(db, sid, a)] == [b]


def _approval(db, sid, run_id="r1", now="2026-12-08T10:00:00"):
    return appdb.add_approval(db, sid, run_id, "web-x", 1, "int-1", {"amount": 80}, now)


def test_decide_approval_once(db):
    sid = _session(db)["id"]
    row = _approval(db, sid)
    assert len(appdb.pending_for_run(db, "r1")) == 1
    assert appdb.pending_for_run(db, "r1")[0]["payload"] == {"amount": 80}
    decided = appdb.decide_approval(db, row, "approve", "ok", "2026-12-08T11:00:00")
    assert decided["status"] == "approved"
    assert decided["note"] == "ok"
    assert appdb.decide_approval(db, row, "deny", None, "2026-12-08T11:01:00") is None
    assert appdb.pending_for_run(db, "r1") == []
    assert len(appdb.approvals_for_run(db, "r1")) == 1


def test_queue_order(db):
    sid = _session(db)["id"]
    first = _approval(db, sid, "r1", "2026-12-08T10:00:00")
    second = _approval(db, sid, "r2", "2026-12-08T10:05:00")
    q = appdb.queue(db)
    assert [r["id"] for r in q["pending"]] == [first, second]
    assert q["pending"][0]["payload"] == {"amount": 80}
    appdb.decide_approval(db, first, "deny", None, "2026-12-08T11:00:00")
    q = appdb.queue(db)
    assert [r["id"] for r in q["pending"]] == [second]
    assert [r["id"] for r in q["recent"]] == [first]
    assert q["recent"][0]["status"] == "denied"


def test_resolved_idle_cutoff(db):
    old = _session(db, "C1")["id"]
    new = _session(db, "C2")["id"]
    busy = _session(db, "C3")["id"]
    late = _session(db, "C4")["id"]
    appdb.add_message(db, old, "customer", "x", "2026-12-08T09:00:00")
    appdb.add_message(db, new, "customer", "x", "2026-12-08T10:00:00")
    appdb.add_message(db, busy, "customer", "x", "2026-12-08T09:00:00")
    appdb.add_message(db, late, "customer", "x", "2026-12-08T09:00:00")
    for sid in (old, new, busy):
        appdb.finish_turn(db, sid, "resolved", "2026-12-08T09:01:00")
    appdb.finish_turn(db, late, "resolved", "2026-12-08T10:00:00")  # resolved long after the last message
    assert appdb.get_session(db, late)["resolved_at"] == "2026-12-08T10:00:00"
    assert appdb.claim_turn(db, busy)
    ids = [s["id"] for s in appdb.resolved_idle(db, "2026-12-08T09:30:00")]
    assert ids == [old]


def test_finish_turn_sets_resolved_at_only_when_resolved(db):
    sid = _session(db)["id"]
    appdb.finish_turn(db, sid, "active", "2026-12-08T10:00:00")
    assert appdb.get_session(db, sid)["resolved_at"] is None
    appdb.finish_turn(db, sid, "resolved", "2026-12-08T10:05:00")
    appdb.finish_turn(db, sid, "closed", "2026-12-08T10:09:00")
    assert appdb.get_session(db, sid)["resolved_at"] == "2026-12-08T10:05:00"


def test_init_adds_resolved_at_to_old_db(tmp_path):
    import sqlite3
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE TABLE sessions (id TEXT PRIMARY KEY, customer_id TEXT, customer_email TEXT, "
        "state TEXT CHECK (state IN ('active','awaiting_approval','resolved','closed')), "
        "busy INTEGER DEFAULT 0, turns INTEGER DEFAULT 0, thread_id TEXT, created_at TEXT, last_customer_at TEXT)"
    )
    conn.execute("INSERT INTO sessions (id, customer_id, state, created_at) VALUES ('s1','C1','resolved','x')")
    conn.commit()
    conn.close()
    appdb.init(path)
    appdb.init(path)  # idempotent
    s = appdb.get_session(path, "s1")
    assert "resolved_at" in s and s["resolved_at"] is None
    appdb.finish_turn(path, "s1", "resolved", "2026-12-08T10:00:00")
    assert appdb.get_session(path, "s1")["resolved_at"] == "2026-12-08T10:00:00"


@pytest.mark.parametrize(
    "outcome,stop,expected",
    [
        ("refunded", "final", "resolved"),
        ("pending_approval", "paused", "awaiting_approval"),
        ("replied_only", "final", "active"),
        ("refused", "final", "resolved"),
        ("replied_only", "model_error", "active"),
    ],
)
def test_state_after(outcome, stop, expected):
    assert appdb.state_after(outcome, stop) == expected


def _race(fn, n=8):
    barrier = threading.Barrier(n)

    def run():
        barrier.wait(timeout=5)
        return fn()

    with ThreadPoolExecutor(max_workers=n) as pool:
        return [f.result() for f in [pool.submit(run) for _ in range(n)]]


def test_claim_turn_concurrent_one_winner(db):
    sid = _session(db)["id"]
    results = _race(lambda: appdb.claim_turn(db, sid))
    assert results.count(True) == 1
    assert appdb.get_session(db, sid)["turns"] == 1


def test_decide_approval_concurrent_one_winner(db):
    row = _approval(db, _session(db)["id"])
    results = _race(lambda: appdb.decide_approval(db, row, "approve", None, "2026-12-08T11:00:00"))
    assert sum(r is not None for r in results) == 1


def test_decide_approval_reports_remaining(db):
    sid = _session(db)["id"]
    a = _approval(db, sid)
    b = appdb.add_approval(db, sid, "r1", "web-x", 2, "int-2", {"amount": 70}, "2026-12-08T10:00:00")
    _approval(db, sid, run_id="other")
    assert appdb.decide_approval(db, a, "approve", None, "2026-12-08T11:00:00")["remaining"] == 1
    assert appdb.decide_approval(db, b, "deny", None, "2026-12-08T11:00:00")["remaining"] == 0


def test_close_if_idle_resolved(db):
    sid = _session(db)["id"]
    assert appdb.close_if_idle_resolved(db, sid) is False  # active
    appdb.finish_turn(db, sid, "resolved", NOW)
    assert appdb.claim_turn(db, sid)
    assert appdb.close_if_idle_resolved(db, sid) is False  # resolved but busy
    appdb.finish_turn(db, sid, "resolved", NOW)
    assert appdb.close_if_idle_resolved(db, sid) is True
    assert appdb.get_session(db, sid)["state"] == "closed"
    assert appdb.close_if_idle_resolved(db, sid) is False
