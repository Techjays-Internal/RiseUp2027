import pytest

from sukhamano import app
from sukhamano import whatsapp as whatsapp_mod


@pytest.fixture
def calls(monkeypatch):
    seen = []
    monkeypatch.setattr(app, "run", lambda event, thread: seen.append(event["kind"]))
    monkeypatch.setattr(app, "simulate_week", lambda: seen.append("simulate"))
    return seen


def msg(sender, text, kind="text"):
    return {"from": sender, "kind": kind, "text": text}


def test_shared_phone_routes_by_content(monkeypatch, calls):
    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("FAMILY_PHONE", "91")
    app.handle(msg("91", "taken", "button"))
    app.handle(msg("91", "feeling dizzy"))
    app.handle(msg("91", "status"))
    app.handle(msg("91", "approve_doctor", "button"))
    assert calls == ["button", "text", "family_reply", "family_reply"]


def test_separate_phones(monkeypatch, calls):
    monkeypatch.setenv("ELDER_PHONE", "91e")
    monkeypatch.setenv("FAMILY_PHONE", "91f")
    app.handle(msg("91f", "hello"))
    app.handle(msg("91e", "hello"))
    app.handle(msg("99", "stranger"))
    assert calls == ["family_reply", "text"]


def test_simulate_command_starts_week(monkeypatch, calls):
    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("FAMILY_PHONE", "91")
    started = []
    monkeypatch.setattr(app.threading, "Thread", lambda target, daemon: type("T", (), {"start": lambda self: started.append(target)})())
    app.handle(msg("91", "/simulate week"))
    app.handle(msg("91", "/simulate family"))
    assert started == [app.simulate_week, app.simulate_family] and calls == []


def test_simulate_week_echoes_each_step(monkeypatch):
    from sukhamano import runtime

    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("ELDER_NAME", "Amma")
    sent, runs = [], []
    monkeypatch.setattr(runtime.whatsapp, "send", lambda to, text, buttons=None: sent.append(text))
    monkeypatch.setattr(runtime, "run", lambda event, thread: runs.append(event["kind"]))
    monkeypatch.setattr(runtime.time, "sleep", lambda s: None)
    runtime.simulate_week()
    assert sent[0].startswith("📅 *Monday*")
    assert "👆 _Amma tapped:_ *Taken*" in sent
    assert "⏳ _No reply from Amma for an hour…_" in sent
    assert "💬 _Amma replied:_ “dizzy again, I skipped the BP tablet today”" in sent
    assert sent[-1].startswith("✅ End of simulated week")
    assert runs.count("check_in") == 5
    assert runtime.scripted_echo("check_in", "", "Amma") is None


def test_simulate_family_mutes_elder_and_shows_family_steps(monkeypatch):
    from langgraph.checkpoint.memory import MemorySaver

    from sukhamano import graph, runtime

    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("FAMILY_PHONE", "91")
    monkeypatch.setenv("ELDER_NAME", "Amma")
    monkeypatch.setenv("FAMILY_NAME", "Paresh")
    sent = []
    monkeypatch.setattr(whatsapp_mod, "send", lambda to, text, buttons=None: sent.append((text, buttons)))
    monkeypatch.setattr(runtime.time, "sleep", lambda s: None)
    monkeypatch.setattr(runtime, "agent", graph.build(checkpointer=MemorySaver()))
    runtime.simulate_family()
    texts = [t for t, _ in sent]
    assert texts[0].startswith("👨‍👩‍👦 *Family view*")
    assert not any(t.startswith("Good morning Amma") for t in texts)  # elder muted
    assert sum(t.startswith("🌙 Amma today") for t in texts) == 5
    assert any(t.startswith("📋 Amma's week") for t in texts)
    assert any(t.startswith("🔔 Heads up about Amma") for t in texts)
    assert any(t.startswith("🩺") for t in texts)
    assert "👆 _Paresh tapped:_ *Book doctor*" in texts
    assert any(t.startswith("Done ✅") for t in texts)
    assert texts[-1] == "✅ End of simulated week (family view)."
    assert graph.MUTED_ROLES == set()


def test_webhook_signature(monkeypatch):
    import hashlib
    import hmac

    from fastapi.testclient import TestClient

    monkeypatch.setattr(app, "handle", lambda msg: None)
    client = TestClient(app.app)
    body = b'{"entry": []}'
    monkeypatch.delenv("WHATSAPP_APP_SECRET", raising=False)
    assert client.post("/webhook", content=body).status_code == 200  # not configured: accepted
    monkeypatch.setenv("WHATSAPP_APP_SECRET", "s3cret")
    good = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert client.post("/webhook", content=body, headers={"X-Hub-Signature-256": good}).status_code == 200
    assert client.post("/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 403
    assert client.post("/webhook", content=body).status_code == 403


def test_trigger_endpoints_are_guarded(monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setattr(app, "run", lambda event, thread: {"decision": event["kind"]})
    client = TestClient(app.app)
    monkeypatch.delenv("SUKHAMANO_ADMIN_TOKEN", raising=False)
    assert client.post("/checkin").status_code == 200  # direct local call
    assert client.post("/checkin", headers={"CF-Connecting-IP": "1.2.3.4"}).status_code == 403  # via tunnel
    monkeypatch.setenv("SUKHAMANO_ADMIN_TOKEN", "tok")
    assert client.post("/evening").status_code == 401
    assert client.post("/evening", headers={"Authorization": "Bearer tok"}).status_code == 200
    assert client.post("/silence", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_question_that_names_the_elder_is_from_family(monkeypatch, calls):
    from sukhamano import llm

    monkeypatch.setenv("ELDER_PHONE", "91")
    monkeypatch.setenv("FAMILY_PHONE", "91")
    monkeypatch.setenv("ELDER_NAME", "Amma")
    monkeypatch.setattr(llm, "available", lambda: True)
    app.handle(msg("91", "Did amma take her bp tablet on Thursday?"))
    app.handle(msg("91", "? how was this week"))
    app.handle(msg("91", "should I take it now?"))  # the elder asking: stays an elder reply
    assert calls == ["family_question", "family_question", "text"]
