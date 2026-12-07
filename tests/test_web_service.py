"""ChatService: chat turns, approvals, resume after restart, and the idle sweeper (offline, scripted model)."""

import json
from datetime import datetime, timedelta

import pytest

from support_resolver.config import Settings
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.web import appdb
from support_resolver.web.service import ChatService, Conflict, reset
from fakes_lc import ScriptedChatModel

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
]}
SORRY = "Sorry, something went wrong on our side. Please try again."
T0 = datetime(2026, 12, 8, 10, 0, 0)

REFUND_SMALL = [[("issue_refund", {"order_id": "O-1042", "reason": "broken"})],
                [("send_reply", {"message": "Refunded $24.99", "kind": "info"})]]
REFUND_GATED = [[("issue_refund", {"order_id": "O-1060", "reason": "broken"})]]
DONE = [[("send_reply", {"message": "Your refund of $89.00 is done", "kind": "info"})]]
REFUSED = [[("send_reply", {"message": "We can't refund this one", "kind": "info"})]]


class Env:
    def __init__(self, tmp_path):
        self.data = tmp_path / "web"
        self.data.mkdir()
        build_db(self.data / "store.db", OVERRIDES)
        self.settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6,
                                 runs_dir=tmp_path / "runs")
        self.now = T0
        self.models: list[ScriptedChatModel] = []
        self.queued: list[list] = []
        self.svc = self.service()

    def factory(self):
        model = ScriptedChatModel(self.queued.pop(0))
        self.models.append(model)
        return model

    def service(self):
        return ChatService(self.data, self.settings, model_factory=self.factory, clock=lambda: self.now)

    def session(self, email=MAYA):
        cust = next(c for c in self.svc.customers() if c["email"] == email)
        return appdb.open_session_for(self.svc.app_path, cust["id"], email, self.now.isoformat())["id"]

    def turn(self, sid, text, script):
        self.queued.append(script)
        self.svc.post_message(sid, text)
        self.svc.run_turn(sid)

    def messages(self, sid):
        return appdb.messages_after(self.svc.app_path, sid, 0)

    def state(self, sid):
        return appdb.get_session(self.svc.app_path, sid)

    def refunds(self):
        conn = connect(self.svc.store_path)
        try:
            return [dict(r) for r in conn.execute("SELECT order_id, amount FROM refunds")]
        finally:
            conn.close()

    def pending(self, sid):
        return [a for a in appdb.queue(self.svc.app_path)["pending"] if a["session_id"] == sid]


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


def test_turn_refund_resolves_session(env):
    sid = env.session()
    env.turn(sid, "O-1042 broke, refund please", REFUND_SMALL)
    msgs = env.messages(sid)
    assert [m["role"] for m in msgs] == ["customer", "agent"]
    assert msgs[1]["run_id"] == f"web-{sid}-1" and msgs[1]["text"] == "Refunded $24.99"
    s = env.state(sid)
    assert s["state"] == "resolved" and s["busy"] == 0
    assert env.refunds() == [{"order_id": "O-1042", "amount": 24.99}]
    assert (env.settings.runs_dir / "web" / f"web-{sid}-1.jsonl").exists()


def test_second_message_while_busy_conflicts(env):
    sid = env.session()
    env.svc.post_message(sid, "hello")
    with pytest.raises(Conflict):
        env.svc.post_message(sid, "hello again")


def _pause(env, sid):
    env.turn(sid, "O-1060 broke, refund please", REFUND_GATED)
    [row] = env.pending(sid)
    return row


def test_gated_refund_pauses_then_approve_resumes(env):
    sid = env.session()
    row = _pause(env, sid)
    assert env.state(sid)["state"] == "awaiting_approval"
    holding = env.messages(sid)[-1]
    assert holding["role"] == "agent" and "$89.00" in holding["text"] and holding["run_id"] == f"web-{sid}-1"
    assert row["run_id"] == f"web-{sid}-1" and row["payload"]["amount"] == 89.0
    with pytest.raises(Conflict):
        env.svc.post_message(sid, "any news?")
    env.queued.append(DONE)
    env.svc.resume(env.svc.decide(row["id"], "approve", None))
    last = env.messages(sid)[-1]
    assert last["text"] == "Your refund of $89.00 is done"
    assert last["paused_run_id"] == f"web-{sid}-1" and last["run_id"] == f"web-{sid}-1-resume"
    assert env.state(sid)["state"] == "resolved"
    assert env.refunds() == [{"order_id": "O-1060", "amount": 89.0}]


def test_deny_note_reaches_model(env):
    sid = env.session()
    row = _pause(env, sid)
    env.queued.append(REFUSED)
    env.svc.resume(env.svc.decide(row["id"], "deny", "Item was used"))
    assert "Item was used" in str(env.models[-1].inputs[0])
    assert env.state(sid)["state"] == "resolved"
    assert env.refunds() == []


def test_double_decision_conflicts_and_resumes_once(env):
    sid = env.session()
    row = _pause(env, sid)
    run_id = env.svc.decide(row["id"], "approve", None)
    with pytest.raises(Conflict):
        env.svc.decide(row["id"], "approve", None)
    env.queued.append(DONE)
    env.svc.resume(run_id)
    assert len(env.refunds()) == 1
    assert len(env.models) == 2  # the turn and one resume


def test_model_error_unlocks_session(env):
    sid = env.session()
    env.turn(sid, "hello", [RuntimeError("boom")])
    last = env.messages(sid)[-1]
    assert last["role"] == "agent" and last["text"] == SORRY and last["run_id"] == f"web-{sid}-1"
    s = env.state(sid)
    assert s["state"] == "active" and s["busy"] == 0
    env.svc.post_message(sid, "still there?")


def test_exception_in_turn_unlocks_session(env):
    sid = env.session()

    def broken():
        raise RuntimeError("no model")

    env.svc.model_factory = broken
    env.svc.post_message(sid, "hello")
    env.svc.run_turn(sid)
    assert env.messages(sid)[-1]["text"] == SORRY
    s = env.state(sid)
    assert s["state"] == "active" and s["busy"] == 0


def test_restart_keeps_pending_approval(env):
    sid = env.session()
    row = _pause(env, sid)
    env.svc.shutdown()
    env.svc = env.service()
    env.queued.append(DONE)
    env.svc.resume(env.svc.decide(row["id"], "approve", None))
    assert env.refunds() == [{"order_id": "O-1060", "amount": 89.0}]
    assert env.state(sid)["state"] == "resolved"


def test_sweep_closes_idle_resolved(env):
    sid = env.session()
    env.turn(sid, "O-1042 broke, refund please", REFUND_SMALL)
    other = env.session(next(c["email"] for c in env.svc.customers() if c["email"] != MAYA))
    env.turn(other, "hi", [[("send_reply", {"message": "Which order?", "kind": "clarification"})]])
    assert env.state(other)["state"] == "active"
    env.now = T0 + timedelta(minutes=4)
    assert env.svc.sweep() == 0
    env.now = T0 + timedelta(minutes=6)
    assert env.svc.sweep() == 1
    last = env.messages(sid)[-1]
    assert last["role"] == "system" and last["text"] == "This chat was closed."
    assert env.state(sid)["state"] == "closed"
    assert env.state(other)["state"] == "active"


def test_two_approvals_decided_concurrently_resume_once(env):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    sid = env.session()
    path = env.svc.app_path
    for i in range(20):
        run_id = f"race-{i}"
        rows = [appdb.add_approval(path, sid, run_id, "t", n, f"int-{n}", {"amount": 80}, "2026-12-08T10:00:00")
                for n in (1, 2)]
        barrier = threading.Barrier(2)

        def go(row):
            barrier.wait(timeout=5)
            return env.svc.decide(row, "approve", None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(go, rows))
        assert results.count(run_id) == 1 and results.count(None) == 1


def test_resolved_but_busy_session_is_not_closed(env):
    sid = env.session()
    env.turn(sid, "O-1042 broke, refund please", REFUND_SMALL)
    env.svc.post_message(sid, "one more thing")  # claims the turn: resolved and busy
    env.now = T0 + timedelta(minutes=6)
    assert env.svc.sweep() == 0
    with pytest.raises(Conflict):
        env.svc.close(sid)
    s = env.state(sid)
    assert s["state"] == "resolved" and s["busy"] == 1
    assert env.messages(sid)[-1]["text"] == "one more thing"


def test_close_only_from_resolved(env):
    sid = env.session()
    with pytest.raises(Conflict):
        env.svc.close(sid)
    env.turn(sid, "O-1042 broke, refund please", REFUND_SMALL)
    env.svc.close(sid)
    assert env.state(sid)["state"] == "closed"
    assert env.messages(sid)[-1]["text"] == "This chat was closed."


def test_customer_scoping_uses_session_email(env):
    other = next(c["email"] for c in env.svc.customers() if c["email"] != MAYA)
    sid = env.session(other)
    env.turn(sid, "Refund O-1042 please", [[("get_order", {"order_id": "O-1042"})],
                                           [("send_reply", {"message": "I can't find that order", "kind": "clarification"})]])
    trace = env.settings.runs_dir / "web" / f"web-{sid}-1.jsonl"
    calls = [e for e in map(json.loads, trace.read_text().splitlines()) if e["type"] == "tool_call"]
    get = next(e for e in calls if e["name"] == "get_order")
    assert "order not found" in json.dumps(get["result"])
    assert env.refunds() == []


def test_validation(env):
    sid = env.session()
    for bad in ("", "   ", "x" * 2001):
        with pytest.raises(ValueError):
            env.svc.post_message(sid, bad)
    assert env.state(sid)["busy"] == 0 and env.messages(sid) == []


def test_customers_and_reset(env):
    custs = env.svc.customers()
    assert custs == sorted(custs, key=lambda c: c["name"])
    maya = next(c for c in custs if c["email"] == MAYA)
    assert maya["order_count"] == 2 and set(maya) == {"id", "name", "email", "order_count"}
    env.svc.shutdown()
    reset(env.data)
    assert not any((env.data / n).exists() for n in ("store.db", "app.db", "checkpoints.db"))


PROCESSED = "Your request was processed, but I couldn't finish my reply. Ask me if anything is unclear."


def test_restart_unlocks_busy_session(env):
    sid = env.session()
    env.svc.post_message(sid, "hello")  # claimed, then the server dies before the turn finishes
    assert env.state(sid)["busy"] == 1
    env.svc.shutdown()
    env.svc = env.service()
    assert env.svc.recover() == []
    s = env.state(sid)
    assert s["busy"] == 0 and s["state"] == "active"
    last = env.messages(sid)[-1]
    assert last["role"] == "agent" and last["text"] == SORRY
    env.svc.post_message(sid, "still there?")
    assert env.state(sid)["busy"] == 1


def test_restart_resumes_decided_but_unresumed_run(env):
    sid = env.session()
    row = _pause(env, sid)
    assert env.svc.recover() == []  # still pending: nothing to resume
    run_id = env.svc.decide(row["id"], "approve", None)  # decided, then the server dies before resuming
    env.svc.shutdown()
    env.svc = env.service()
    assert env.svc.recover() == [run_id]
    env.queued.append(DONE)
    env.svc.resume(run_id)
    assert env.refunds() == [{"order_id": "O-1060", "amount": 89.0}]
    assert env.state(sid)["state"] == "resolved"
    assert env.svc.recover() == []  # the resumed reply is there now


def test_resolved_after_slow_approval_is_not_closed_at_once(env):
    sid = env.session()
    row = _pause(env, sid)  # the customer's last message is at T0
    env.now = T0 + timedelta(minutes=6)
    env.queued.append(DONE)
    env.svc.resume(env.svc.decide(row["id"], "approve", None))
    assert env.state(sid)["state"] == "resolved"
    assert env.svc.sweep() == 0
    env.now = T0 + timedelta(minutes=12)
    assert env.svc.sweep() == 1
    assert env.state(sid)["state"] == "closed"


def test_remedy_done_but_reply_unfinished(env):
    from dataclasses import replace
    env.svc.settings = replace(env.settings, max_steps=1)
    sid = env.session()
    env.turn(sid, "O-1042 broke, refund please", [[("issue_refund", {"order_id": "O-1042", "reason": "broken"})]])
    assert env.refunds() == [{"order_id": "O-1042", "amount": 24.99}]
    last = env.messages(sid)[-1]
    assert last["role"] == "agent" and last["text"] == PROCESSED
    assert env.state(sid)["state"] == "resolved"


def test_nothing_done_and_reply_unfinished_says_sorry(env):
    from dataclasses import replace
    env.svc.settings = replace(env.settings, max_steps=1)
    sid = env.session()
    env.turn(sid, "where is O-1042?", [[("get_order", {"order_id": "O-1042"})]])
    assert env.messages(sid)[-1]["text"] == SORRY
    assert env.state(sid)["state"] == "active"
