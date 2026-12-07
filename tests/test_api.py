"""HTTP API with a fake agent (no LLM): chat sessions, stage, trace endpoint, validation, UI serving."""

import pytest
from fastapi.testclient import TestClient

from support_agent.api import app as app_module
from support_agent.api import sessions as sessions_module
from support_agent.api.app import create_app
from support_agent.tools import Session, call_tool

from .conftest import EMILY


class FakeAgent:
    """Behaves like SupportAgent from the API's point of view; drives real tools by keyword."""

    def __init__(self, settings, tracer):
        self.settings, self.tracer = settings, tracer
        self.session = Session(db_path=settings.db_path, today=settings.store_today, tracer=tracer)

    def reply(self, message: str) -> str:
        self.tracer.model_call(model="fake", latency_ms=5, input_tokens=100, output_tokens=10, text="", tool_calls=[])
        if "verify" in message:
            call_tool(self.session, "verify_customer", EMILY)
        if "exchange" in message:
            call_tool(self.session, "resolve_case",
                      {"order_id": "A1001", "reason": "defective", "action": "exchange"})
        return f"echo: {message}"


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings, agent_factory=FakeAgent, dist=None))


def test_health(client, monkeypatch):
    monkeypatch.setattr(app_module, "gateway_health", lambda s: (True, "SubAPI ok"))
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "llm_message": "SubAPI ok", "model": r.json()["model"], "store_today": "2026-12-01",
                        "agent_mode": "skills"}


def test_health_reports_gateway_down(client):
    body = client.get("/api/health").json()  # settings point at port 9: nothing listening
    assert body["ok"] is False and "not reachable" in body["llm_message"]


def test_new_chat_creates_session(client):
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200
    body = r.json()
    assert body["reply"] == "echo: hello" and len(body["session_id"]) == 12
    assert body["stage"]["code"] == "NEW"
    assert body["turn"]["model_calls"] == 1 and body["turn"]["total_tokens"] == 110


def test_health_reports_agent_mode(settings, monkeypatch):
    from dataclasses import replace
    monkeypatch.setattr(app_module, "gateway_health", lambda s: (True, "SubAPI ok"))
    c = TestClient(create_app(replace(settings, agent_mode="case"), agent_factory=FakeAgent, dist=None))
    assert c.get("/api/health").json()["agent_mode"] == "case"


def test_create_session_gives_run_id_before_first_message(client):
    r = client.post("/api/sessions")
    assert r.status_code == 200
    sid, run_id = r.json()["session_id"], r.json()["run_id"]
    assert len(sid) == 12 and run_id == sid
    # the trace can be read before any message (the UI polls it during the first turn)
    assert [e["event"] for e in client.get(f"/api/traces/{run_id}").json()["events"]] == ["run_start"]

    body = client.post("/api/chat", json={"session_id": sid, "message": "hello"}).json()
    assert body["session_id"] == sid and body["run_id"] == run_id
    kinds = [e["event"] for e in client.get(f"/api/traces/{run_id}").json()["events"]]
    assert kinds.count("run_start") == 1 and "model_call" in kinds


def test_created_sessions_share_the_session_limit(settings, monkeypatch):
    monkeypatch.setattr(sessions_module, "MAX_SESSIONS", 2)
    c = TestClient(create_app(settings, agent_factory=FakeAgent, dist=None))
    first = c.post("/api/sessions").json()["session_id"]
    c.post("/api/sessions")
    c.post("/api/sessions")
    # the oldest one was evicted, so its id now starts a new conversation
    assert c.post("/api/chat", json={"session_id": first, "message": "hi"}).json()["session_id"] != first


def test_stage_moves_new_verified_resolved(client):
    sid = client.post("/api/chat", json={"message": "hello"}).json()["session_id"]
    b2 = client.post("/api/chat", json={"session_id": sid, "message": "please verify me"}).json()
    b3 = client.post("/api/chat", json={"session_id": sid, "message": "yes, exchange"}).json()
    assert b2["session_id"] == b3["session_id"] == sid
    assert b2["stage"]["code"] == "VERIFIED"
    assert b3["stage"] == {"code": "RESOLVED", "label": "Resolved", "action": "exchange", "order_id": "A1001",
                          "skill": "returns"}


def test_turn_stats_are_per_turn_not_cumulative(client):
    sid = client.post("/api/chat", json={"message": "one"}).json()["session_id"]
    turn2 = client.post("/api/chat", json={"session_id": sid, "message": "two"}).json()["turn"]
    assert turn2["model_calls"] == 1


def test_unknown_session_starts_a_new_one(client):
    r = client.post("/api/chat", json={"session_id": "doesnotexist", "message": "hi"}).json()
    assert r["session_id"] != "doesnotexist"


@pytest.mark.parametrize("payload", [{"message": ""}, {"message": "x" * 2001}, {}])
def test_chat_validation(client, payload):
    assert client.post("/api/chat", json=payload).status_code == 422


def test_trace_endpoint_returns_conversation_events(client):
    body = client.post("/api/chat", json={"message": "please verify me"}).json()
    r = client.get(f"/api/traces/{body['run_id']}")
    assert r.status_code == 200
    kinds = [e["event"] for e in r.json()["events"]]
    assert kinds[0] == "run_start" and "model_call" in kinds and "tool_call" in kinds and "turn_summary" in kinds


def test_trace_errors(client):
    assert client.get("/api/traces/nope").status_code == 404
    assert client.get("/api/traces/bad.id").status_code == 400


def test_sessions_are_evicted_oldest_first(settings, monkeypatch):
    monkeypatch.setattr(sessions_module, "MAX_SESSIONS", 2)
    store = sessions_module.SessionStore(settings, FakeAgent)
    first = store.get_or_create(None)
    store.get_or_create(None)
    store.get_or_create(None)
    assert len(store) == 2
    assert first.tracer.events[-1]["status"] == "evicted"


def test_serves_built_ui_with_spa_fallback(settings, tmp_path):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<html>app</html>")
    (dist / "assets" / "app.js").write_text("console.log(1)")
    c = TestClient(create_app(settings, agent_factory=FakeAgent, dist=dist))
    assert c.get("/").text == "<html>app</html>"
    assert c.get("/some/client/route").text == "<html>app</html>"
    assert c.get("/assets/app.js").text == "console.log(1)"
    assert c.get("/api/unknown").status_code == 404


def test_unknown_session_resumes_only_if_saved(settings):
    from support_agent.api.sessions import SessionStore
    saved = {"abcdef123456"}
    store = SessionStore(settings, agent_factory=FakeAgent, can_resume=lambda s, sid: sid in saved)
    assert store.get_or_create("abcdef123456").id == "abcdef123456"   # saved: same conversation
    assert store.get_or_create("000000000000").id != "000000000000"   # not saved: a new one
    assert store.get_or_create("../../etc").id != "../../etc"          # malformed ids never used


def test_approvals_list_and_decide(client, settings):
    pending = client.get("/api/approvals").json()
    assert [(a["order_id"], a["action"], a["amount"]) for a in pending] == [("A1018", "refund", 5999)]
    aid = pending[0]["id"]

    r = client.post(f"/api/approvals/{aid}", json={"decision": "approve", "reviewer": "asha"})
    assert r.status_code == 200 and r.json()["status"] == "approved" and r.json()["decided_by"] == "asha"
    assert client.get("/api/approvals").json() == []
    assert [a["id"] for a in client.get("/api/approvals?status=approved").json()] == [aid]

    assert client.post(f"/api/approvals/{aid}", json={"decision": "reject"}).status_code == 409  # already decided
    assert client.post("/api/approvals/99999", json={"decision": "approve"}).status_code == 404
    assert client.post(f"/api/approvals/{aid}", json={"decision": "maybe"}).status_code == 422
    assert client.get("/api/approvals?status=everything").status_code == 422


def test_approved_refund_shows_up_in_refund_status(client, settings, session):
    aid = client.get("/api/approvals").json()[0]["id"]
    client.post(f"/api/approvals/{aid}", json={"decision": "approve"})
    call_tool(session, "verify_customer", {"email": "laura.bennett@example.com", "phone_last4": "6621"})
    refund = call_tool(session, "get_payments", {"order_id": "A1018"})["refunds"][0]
    assert refund["status"] == "approved" and refund["note"].startswith("Approved and issued")
    assert "expected_in_account_by" in refund
