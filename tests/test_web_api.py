"""The web app's HTTP API: sign-in, sessions, messages, traces, approvals (offline, scripted model)."""

import json
import sqlite3
import time
from datetime import datetime

import pytest
from fakes_lc import ScriptedChatModel
from fastapi.testclient import TestClient

from support_resolver.config import Settings
from support_resolver.store.seed import build_db
from support_resolver.web.app import create_app
from support_resolver.web.service import ChatService

MAYA = "maya.k@example.com"
OVERRIDES = {"orders": [
    {"id": "O-1042", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 24.99},
    {"id": "O-1060", "customer_email": MAYA, "status": "delivered", "delivered_days_ago": 5, "total": 89.0},
]}
T0 = datetime(2026, 12, 8, 10, 0, 0)
REFUND_SMALL = [[("issue_refund", {"order_id": "O-1042", "reason": "broken"})],
                [("send_reply", {"message": "Refunded $24.99", "kind": "info"})]]
REFUND_GATED = [[("issue_refund", {"order_id": "O-1060", "reason": "broken"})]]
DONE = [[("send_reply", {"message": "Your refund of $89.00 is done", "kind": "info"})]]
ESCALATE = [[("escalate_to_human", {"order_id": "O-1042", "reason": "parcel reported lost"})],
            [("send_reply", {"message": "A person will contact you", "kind": "info"})]]


class Env:
    def __init__(self, tmp_path):
        data = tmp_path / "web"
        data.mkdir()
        build_db(data / "store.db", OVERRIDES)
        settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", max_steps=6,
                            runs_dir=tmp_path / "runs")
        self.queued: list[list] = []
        self.svc = ChatService(data, settings, model_factory=lambda: ScriptedChatModel(self.queued.pop(0)),
                               clock=lambda: T0)
        self.app = create_app(self.svc, sweep_every_s=3600)
        custs = self.svc.customers()
        self.maya = next(c["id"] for c in custs if c["email"] == MAYA)
        self.other = next(c["id"] for c in custs if c["email"] != MAYA)

    def client(self, customer_id=None) -> TestClient:
        c = TestClient(self.app)
        if customer_id:
            assert c.post("/api/signin", json={"customer_id": customer_id}).status_code == 200
        return c

    def session(self, client) -> str:
        r = client.post("/api/sessions")
        assert r.status_code == 200
        return r.json()["id"]

    def say(self, client, sid, text, script):
        self.queued.append(script)
        return client.post(f"/api/sessions/{sid}/messages", json={"text": text})


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    yield e
    e.svc.shutdown()


def test_customers_listed(env):
    r = env.client().get("/api/customers")
    assert r.status_code == 200 and any(c["id"] == env.maya for c in r.json())


def test_signin_and_open_session(env):
    c = env.client()
    assert c.post("/api/signin", json={"customer_id": "C-NOPE"}).status_code == 404
    r = c.post("/api/signin", json={"customer_id": env.maya})
    assert r.status_code == 200 and c.cookies.get("customer_id") == env.maya
    s = c.post("/api/sessions").json()
    assert s["customer_id"] == env.maya and s["customer_email"] == MAYA and s["state"] == "active"
    assert c.post("/api/sessions").json()["id"] == s["id"]  # the same open session


def test_open_session_requires_cookie(env):
    assert env.client().post("/api/sessions").status_code == 401


def test_orders_require_signin(env):
    assert env.client().get("/api/orders").status_code == 401
    c = env.client()
    c.cookies.set("customer_id", "C-NOPE")
    assert c.get("/api/orders").status_code == 401


def test_orders_scoped_to_signed_in_customer(env):
    body = env.client(env.maya).get("/api/orders").json()
    assert body["today"] == "2026-12-01"
    ids = [o["id"] for o in body["orders"]]
    assert {"O-1042", "O-1060"} <= set(ids)
    other_ids = {o["id"] for o in env.client(env.other).get("/api/orders").json()["orders"]}
    assert not other_ids & set(ids)
    o = next(o for o in body["orders"] if o["id"] == "O-1042")
    assert o["status"] == "delivered" and o["total"] == 24.99 and o["items"]
    assert o["refunded"] == 0 and o["replaced"] == 0 and o["under_review"] is False
    dates = [o["placed_date"] for o in body["orders"]]
    assert dates == sorted(dates, reverse=True)


def test_orders_show_refund_and_review(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 broke", REFUND_SMALL)
    env.say(c, sid, "O-1060 broke too", REFUND_GATED)
    by_id = {o["id"]: o for o in c.get("/api/orders").json()["orders"]}
    assert by_id["O-1042"]["refunded"] == 24.99
    assert by_id["O-1060"]["under_review"] is True and by_id["O-1060"]["refunded"] == 0


def test_message_runs_turn(env):
    c = env.client(env.maya)
    sid = env.session(c)
    assert env.say(c, sid, "O-1042 broke, refund please", REFUND_SMALL).status_code == 202
    body = c.get(f"/api/sessions/{sid}").json()
    assert body["session"]["state"] == "resolved"
    assert [(m["role"], m["text"]) for m in body["messages"]] == [
        ("customer", "O-1042 broke, refund please"), ("agent", "Refunded $24.99")]


def test_other_customer_gets_404(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 broke, refund please", REFUND_SMALL)
    mid = c.get(f"/api/sessions/{sid}").json()["messages"][-1]["id"]
    intruder = env.client(env.other)
    responses = [
        intruder.get(f"/api/sessions/{sid}"),
        intruder.post(f"/api/sessions/{sid}/messages", json={"text": "hi"}),
        intruder.get(f"/api/sessions/{sid}/events?after=0"),
        intruder.get(f"/api/sessions/{sid}/messages/{mid}/trace"),
        intruder.post(f"/api/sessions/{sid}/close"),
    ]
    missing = intruder.get("/api/sessions/no-such-session")
    assert missing.status_code == 404
    for r in responses:
        assert r.status_code == 404 and r.json() == missing.json()
    assert c.get(f"/api/sessions/{sid}").json()["session"]["state"] == "resolved"  # nothing changed


def test_message_validation_400(env):
    c = env.client(env.maya)
    sid = env.session(c)
    for bad in ("", "   ", "x" * 2001):
        assert c.post(f"/api/sessions/{sid}/messages", json={"text": bad}).status_code == 400
    assert c.get(f"/api/sessions/{sid}").json()["messages"] == []


def test_message_while_awaiting_409(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1060 broke, refund please", REFUND_GATED)
    assert c.get(f"/api/sessions/{sid}").json()["session"]["state"] == "awaiting_approval"
    assert c.post(f"/api/sessions/{sid}/messages", json={"text": "any news?"}).status_code == 409


def _pause_and_approve(env, c):
    sid = env.session(c)
    env.say(c, sid, "O-1060 broke, refund please", REFUND_GATED)
    admin = env.client()
    [item] = admin.get("/api/admin/approvals").json()["pending"]
    env.queued.append(DONE)
    assert admin.post(f"/api/admin/approvals/{item['id']}", json={"decision": "approve", "note": None}).status_code == 202
    return sid


def test_trace_endpoint_segments(env):
    c = env.client(env.maya)
    sid = _pause_and_approve(env, c)
    last = c.get(f"/api/sessions/{sid}").json()["messages"][-1]
    assert last["text"] == "Your refund of $89.00 is done" and last["paused_run_id"]
    r = c.get(f"/api/sessions/{sid}/messages/{last['id']}/trace")
    assert r.status_code == 200
    body = r.json()
    first, second = body["segments"]
    assert first["run_id"] == last["paused_run_id"] and second["run_id"] == last["run_id"]
    first_types = [e["type"] for e in first["events"]]
    assert first_types[0] == "run_start" and first_types[-2:] == ["paused", "run_end"]
    assert second["events"][-1]["type"] == "run_end"
    assert body["totals"]["model_calls"] == 2 and body["totals"]["tool_calls"] >= 2
    # The customer's own message has no run.
    customer_mid = c.get(f"/api/sessions/{sid}").json()["messages"][0]["id"]
    assert c.get(f"/api/sessions/{sid}/messages/{customer_mid}/trace").status_code == 404
    # The admin view of the same trace needs no cookie.
    admin = env.client()
    assert admin.get(f"/api/admin/sessions/{sid}/messages/{last['id']}/trace").json() == body
    assert admin.get(f"/api/admin/sessions/{sid}").json()["session"]["id"] == sid


def test_trace_of_message_in_another_session_404(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 broke, refund please", REFUND_SMALL)
    mid = c.get(f"/api/sessions/{sid}").json()["messages"][-1]["id"]
    o = env.client(env.other)
    other_sid = env.session(o)
    assert o.get(f"/api/sessions/{other_sid}/messages/{mid}/trace").status_code == 404


def test_admin_queue_card_fields(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1060 broke, refund please", REFUND_GATED)
    body = env.client().get("/api/admin/approvals").json()
    [item] = body["pending"]
    assert item["session_id"] == sid
    payload = item["payload"]
    assert payload["amount"] == 89.0 and payload["reason"] == "broken" and "auto-approve" in payload["policy_summary"]
    assert item["items"] and all({"sku", "name", "price", "qty"} <= set(i) for i in item["items"])
    assert item["prior_remedies"] == {"refunds": [], "replacements": []}
    assert [m["role"] for m in item["recent_messages"]] == ["customer", "agent"]
    assert item["customer_email"] == MAYA
    maya = next(c for c in env.svc.customers() if c["email"] == MAYA)
    assert item["customer_name"] == maya["name"]
    assert body["recent"] == []


def test_admin_double_decide_409(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1060 broke, refund please", REFUND_GATED)
    admin = env.client()
    [item] = admin.get("/api/admin/approvals").json()["pending"]
    assert admin.post(f"/api/admin/approvals/{item['id']}", json={"decision": "maybe"}).status_code == 400
    env.queued.append(DONE)
    assert admin.post(f"/api/admin/approvals/{item['id']}", json={"decision": "approve"}).status_code == 202
    assert admin.post(f"/api/admin/approvals/{item['id']}", json={"decision": "approve"}).status_code == 409
    assert c.get(f"/api/sessions/{sid}").json()["session"]["state"] == "resolved"
    assert admin.get("/api/admin/approvals").json()["recent"][0]["status"] == "approved"


def test_escalation_reaches_admin_linked_to_chat(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 never came", ESCALATE)
    admin = env.client()
    data = admin.get("/api/admin/escalations").json()
    [item] = data["open"]
    assert data["handled"] == []
    assert item["session_id"] == sid and item["run_id"] == f"web-{sid}-1"
    assert item["order_id"] == "O-1042" and item["reason"] == "parcel reported lost"
    assert item["customer_email"] == MAYA and item["customer_name"]
    assert item["order"]["status"] == "delivered" and item["order"]["items"]
    assert item["session_state"] == "resolved"
    assert [m["role"] for m in item["recent_messages"]] == ["customer", "agent"]
    by_id = {o["id"]: o for o in c.get("/api/orders").json()["orders"]}
    assert by_id["O-1042"]["escalation"] == "open" and by_id["O-1060"]["escalation"] is None


def test_handle_escalation_posts_note_and_409_twice(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 never came", ESCALATE)
    admin = env.client()
    [item] = admin.get("/api/admin/escalations").json()["open"]
    r = admin.post(f"/api/admin/escalations/{item['id']}", json={"note": "  We sent a new parcel today.  "})
    assert r.status_code == 200 and r.json()["status"] == "handled"
    assert admin.post(f"/api/admin/escalations/{item['id']}", json={}).status_code == 409
    assert admin.post("/api/admin/escalations/999", json={}).status_code == 409
    data = admin.get("/api/admin/escalations").json()
    assert data["open"] == [] and data["handled"][0]["note"] == "We sent a new parcel today."
    last = c.get(f"/api/sessions/{sid}").json()["messages"][-1]
    assert (last["role"], last["text"]) == ("system", "Message from our support team: We sent a new parcel today.")
    assert next(o for o in c.get("/api/orders").json()["orders"] if o["id"] == "O-1042")["escalation"] == "handled"


def test_handle_escalation_without_note_posts_nothing(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 never came", ESCALATE)
    admin = env.client()
    [item] = admin.get("/api/admin/escalations").json()["open"]
    assert admin.post(f"/api/admin/escalations/{item['id']}", json={"note": "   "}).status_code == 200
    assert c.get(f"/api/sessions/{sid}").json()["messages"][-1]["role"] == "agent"
    assert admin.post(f"/api/admin/escalations/{item['id']}", json={"note": "x" * 2001}).status_code == 400


def test_backfill_links_unrecorded_store_escalations(env):
    c = env.client(env.maya)
    sid = env.session(c)
    conn = sqlite3.connect(env.svc.store_path)
    conn.execute("INSERT INTO escalations (order_id, reason, created_at) VALUES ('O-1060', 'old one', '2026-12-08T09:00:00')")
    conn.execute("INSERT INTO escalations (order_id, reason, created_at) VALUES (NULL, 'no order', '2026-12-08T09:01:00')")
    conn.commit()
    conn.close()
    env.svc.recover()
    env.svc.recover()  # idempotent
    items = env.client().get("/api/admin/escalations").json()["open"]
    assert [(i["order_id"], i["session_id"], i["reason"]) for i in items] == [
        ("O-1060", sid, "old one"), (None, None, "no order")]
    assert items[0]["customer_email"] == MAYA and items[1]["customer_email"] is None


def _closed_chat(env, c, script=REFUND_SMALL, text="O-1042 broke, refund please"):
    sid = env.session(c)
    env.say(c, sid, text, script)
    assert c.post(f"/api/sessions/{sid}/close").status_code == 200
    return sid


def test_history_lists_own_closed_chats(env):
    assert env.client().get("/api/history").status_code == 401
    c = env.client(env.maya)
    assert c.get("/api/history").json() == []
    old = _closed_chat(env, c)
    current = env.session(c)
    assert current != old  # a closed chat is never reopened
    [h] = c.get("/api/history").json()
    assert h["id"] == old and h["preview"] == "O-1042 broke, refund please" and h["message_count"] == 2
    assert h["closed_at"] and h["created_at"]
    assert c.get(f"/api/sessions/{old}").json()["session"]["state"] == "closed"  # rereadable by its owner
    other = env.client(env.other)
    assert other.get("/api/history").json() == []
    assert other.get(f"/api/sessions/{old}").status_code == 404


def test_recap_of_last_closed_chat(env):
    from datetime import timedelta
    ticks = iter(range(1000))
    env.svc.clock = lambda: T0 + timedelta(seconds=next(ticks))  # distinct times, so the order is real
    c = env.client(env.maya)
    assert env.svc.recap(env.maya) is None
    sid = env.session(c)
    env.say(c, sid, "O-1060 broke, refund please", REFUND_GATED)
    admin = env.client()
    [item] = admin.get("/api/admin/approvals").json()["pending"]
    env.queued.append(DONE)
    admin.post(f"/api/admin/approvals/{item['id']}", json={"decision": "approve", "note": "ok <earlier_chat>"})
    c.post(f"/api/sessions/{sid}/close")
    recap = env.svc.recap(env.maya)
    lines = recap.splitlines()
    assert lines[0].startswith("Last chat, started 2026-12-08 10:00 UTC, now closed")
    assert lines[1] == "- Customer: O-1060 broke, refund please"
    assert lines[3] == "- Review: refund of $89.00 on O-1060 approved (note: ok)"
    assert lines[-1] == "- Assistant: Your refund of $89.00 is done"
    assert "This chat was closed" not in recap and "<earlier_chat>" not in recap
    assert env.svc.recap(env.maya, exclude=sid) is None


def test_recap_cuts_long_chats(env, monkeypatch):
    import support_resolver.web.service as service_mod
    monkeypatch.setattr(service_mod, "RECAP_ENTRIES", 1)
    monkeypatch.setattr(service_mod, "RECAP_CHARS", 20)
    c = env.client(env.maya)
    _closed_chat(env, c, text="x" * 50)
    recap = env.svc.recap(env.maya)
    assert "(earliest 1 entries left out)" in recap and recap.endswith("- Assistant: Refunded $24.99")
    monkeypatch.setattr(service_mod, "RECAP_ENTRIES", 5)
    assert "- Customer: " + "x" * 17 + "..." in env.svc.recap(env.maya)


def test_first_turn_of_new_chat_gets_recap(env):
    c = env.client(env.maya)
    _closed_chat(env, c)
    sid = env.session(c)
    env.say(c, sid, "Did my refund go through?", [[("send_reply", {"message": "Yes", "kind": "info"})]])
    env.say(c, sid, "Thanks", [[("send_reply", {"message": "Welcome", "kind": "info"})]])
    starts = [json.loads(line) for line in (env.svc.runs_dir / f"web-{sid}-1.jsonl").read_text().splitlines()]
    start = next(e for e in starts if e["type"] == "run_start")
    assert "- Customer: O-1042 broke, refund please" in start["earlier_chat"]
    second = [json.loads(line) for line in (env.svc.runs_dir / f"web-{sid}-2.jsonl").read_text().splitlines()]
    assert "earlier_chat" not in next(e for e in second if e["type"] == "run_start")


def test_close_only_when_resolved(env):
    c = env.client(env.maya)
    sid = env.session(c)
    assert c.post(f"/api/sessions/{sid}/close").status_code == 409
    env.say(c, sid, "O-1042 broke, refund please", REFUND_SMALL)
    assert c.post(f"/api/sessions/{sid}/close").status_code == 200
    body = c.get(f"/api/sessions/{sid}").json()
    assert body["session"]["state"] == "closed" and body["messages"][-1]["text"] == "This chat was closed."
    assert env.session(c) != sid  # a new session opens after close


def test_events_stream_for_closed_session(env):
    c = env.client(env.maya)
    sid = env.session(c)
    env.say(c, sid, "O-1042 broke, refund please", REFUND_SMALL)
    c.post(f"/api/sessions/{sid}/close")
    r = c.get(f"/api/sessions/{sid}/events?after=0")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/event-stream")
    assert r.text.count("event: message") == 3 and '"state": "closed"' in r.text


def test_lifespan_sweeps_and_shuts_down(env, monkeypatch):
    calls = []
    monkeypatch.setattr(env.svc, "sweep", lambda: calls.append(1) or 0)
    app = create_app(env.svc, sweep_every_s=0.01)
    with TestClient(app) as c:
        deadline = time.time() + 2
        while not calls and time.time() < deadline:
            time.sleep(0.01)
        assert c.get("/api/customers").status_code == 200
    assert calls
    with pytest.raises(sqlite3.ProgrammingError):  # the checkpoint connection was closed on shutdown
        env.svc._cp_conn.execute("SELECT 1")


def test_lifespan_recovers_and_resumes_in_background(env, monkeypatch):
    import threading
    resumed, release = [], threading.Event()

    def slow_resume(run_id):
        release.wait(5)
        resumed.append(run_id)

    monkeypatch.setattr(env.svc, "recover", lambda: ["run-a", "run-b"])
    monkeypatch.setattr(env.svc, "resume", slow_resume)
    app = create_app(env.svc, sweep_every_s=3600)
    with TestClient(app) as c:
        assert c.get("/api/customers").status_code == 200  # startup did not wait for the resumes
        assert resumed == []
        release.set()
        deadline = time.time() + 2
        while len(resumed) < 2 and time.time() < deadline:
            time.sleep(0.01)
    assert sorted(resumed) == ["run-a", "run-b"]


def test_pages_served_from_static(env, tmp_path, monkeypatch):
    from support_resolver.web import app as web_app
    static = tmp_path / "static"
    static.mkdir()
    (static / "chat.html").write_text("<p>chat page</p>")
    monkeypatch.setattr(web_app, "STATIC", static)
    c = env.client()
    r = c.get("/chat/abc")
    assert r.status_code == 200 and "chat page" in r.text and r.headers["content-type"].startswith("text/html")
    assert c.get("/admin/approvals").status_code == 404  # no file yet


def test_main_runs_uvicorn(tmp_path, monkeypatch):
    import uvicorn

    from support_resolver.web import app as web_app
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_BASE_URL", "http://x")
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("MODEL", "claude/sonnet")
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port, **kw: seen.update(app=app, host=host, port=port, **kw))
    (tmp_path / "data" / "web").mkdir(parents=True)
    (tmp_path / "data" / "web" / "app.db").write_text("junk")
    web_app.main(["--port", "8123", "--reset"])
    assert seen["host"] == "127.0.0.1" and seen["port"] == 8123
    assert seen["timeout_graceful_shutdown"] == 2
    assert (tmp_path / "data" / "web" / "store.db").exists()
    seen["app"].state.service.shutdown()
