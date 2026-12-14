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


def test_worklist_survives_eval_repeat_traces(tmp_path):
    """Week 3 eval repeats write `<case>-<ms>-r<n>.jsonl`; the worklist must still list and sort them."""
    from priorauth.api import _run_ids_for, parse_run_id

    assert parse_run_id("case_008-1797576639090") == ("case_008", 1797576639090, 0)
    assert parse_run_id("case_008-1797576639090-r2") == ("case_008", 1797576639090, 2)
    for stem in ("case_008-1797576639090", "case_008-1797576639090-r2", "case_008-1797576700000-r1"):
        (tmp_path / f"{stem}.jsonl").write_text("")
    assert _run_ids_for("case_008") == [
        "case_008-1797576700000-r1", "case_008-1797576639090-r2", "case_008-1797576639090",
    ]
    assert TestClient(app).get("/api/cases").status_code == 200
