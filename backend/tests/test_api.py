from fastapi.testclient import TestClient

from medbuddy import api

client = TestClient(api.app)

FAKE_RESULT = {
    "run_id": "abc123", "thread_id": "t1", "stop_reason": "answered", "tools_called": [],
    "answer": {"verdict": "out_of_scope", "medicines": [], "interactions": [],
               "message": "I can only help with medicines."},
    "usage": {"model_calls": 1, "tool_calls": 0, "input_tokens": 10, "output_tokens": 5,
              "cost_usd": 0, "latency_ms": 12},
    "trace_path": "traces/x.jsonl", "trace": [{"kind": "run_start"}],
}


def test_health_reports_data_and_config():
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["data_records"] == {"medicines": 17, "jan_aushadhi": 16, "interactions": 8}
    assert "env_configured" in body


def test_chat_returns_answer_without_raw_trace(monkeypatch):
    seen = {}

    def fake_run(message, thread_id=None):
        seen.update(message=message, thread_id=thread_id)
        return FAKE_RESULT

    monkeypatch.setattr(api, "run_agent", fake_run)
    response = client.post("/chat", json={"message": "weather?", "thread_id": "t1"})
    assert response.status_code == 200
    body = response.json()
    assert body["answer"]["verdict"] == "out_of_scope"
    assert "trace" not in body and body["trace_path"] == "traces/x.jsonl"
    assert seen == {"message": "weather?", "thread_id": "t1"}


def test_chat_thread_is_optional(monkeypatch):
    monkeypatch.setattr(api, "run_agent", lambda message, thread_id=None: {**FAKE_RESULT, "thread_id": thread_id})
    assert client.post("/chat", json={"message": "hi"}).json()["thread_id"] is None


def test_chat_rejects_missing_message():
    assert client.post("/chat", json={}).status_code == 422
