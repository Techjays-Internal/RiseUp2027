"""API smoke test with the scripted fake model."""
import time

from fastapi.testclient import TestClient

from priorauth import llm
from priorauth.api import app

from fake_llm import FakeClient


def test_run_pause_review_via_api(monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "fake-model")
    monkeypatch.setenv("OPENAI_API_KEY", "test")
    llm.set_client(FakeClient([[("search_chart", {"resource_type": "ImagingStudy", "query": "MRI"}),
                                ("search_chart", {"resource_type": "Procedure", "query": "physio"})]], {
        "criteria": [{"id": f"C{i}", "status": "met" if i != 4 else "not_met", "rationale": "r",
                      "evidence_ids": ["search-1", "search-2"]} for i in range(1, 6)],
        "red_flag": {"present": False}, "summary": "s"}))
    c = TestClient(app)
    assert c.get("/api/config").json()["configured"]
    cases = c.get("/api/cases").json()
    assert len(cases) >= 15
    run_id = c.post("/api/runs", json={"case_id": "case_001"}).json()["run_id"]
    for _ in range(50):
        detail = c.get(f"/api/runs/{run_id}").json()
        if detail["state"] != "running":
            break
        time.sleep(0.1)
    assert detail["state"] == "awaiting_review", detail
    assert detail["packet"]["status"] == "ready_to_submit"
    r = c.post(f"/api/runs/{run_id}/review", json={"decision": "return_for_info", "note": "check PT"})
    assert r.status_code == 200
    assert c.get(f"/api/runs/{run_id}").json()["state"] == "completed"
    assert c.post(f"/api/runs/{run_id}/review", json={"decision": "sign_off"}).status_code == 409
    llm.set_client(None)
