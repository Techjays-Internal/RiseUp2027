"""The demo UI's API, offline: the same graph and scorer, with the fake model from test_agent."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from test_agent import RECORD, answer, fake_client
from triage.agent import TriageAgent
from triage.cli import DEFAULT_GOLD
from triage.evaluate import load_gold
from triage.schema import LineItem, TriageResult
from triage.web import create_app

CASES = load_gold(DEFAULT_GOLD)
SETTINGS = {"model": "claude-opus-5-5", "effort": "medium", "prompt": "v1", "backend": "api"}


def echo_gold(request):
    by_body = {c.mail.body: c.gold for c in CASES}
    content = request["messages"][0]["content"]
    gold = next(g for body, g in by_body.items() if body in content)
    items = [LineItem(sku=i.sku, description=i.description, quantity=i.quantity, unit=None)
             for i in gold.items]
    fields = gold.model_dump(exclude={"forbid_in_summary", "note", "items"})
    return answer(TriageResult(**fields, items=items, summary="ok"))


@pytest.fixture
def make(tmp_path):
    def build(respond=lambda r: answer(RECORD)):
        app = create_app(lambda model: TriageAgent(fake_client(respond), model), CASES,
                         tmp_path / "results", tmp_path / "results" / "reviews.jsonl", SETTINGS)
        return TestClient(app), tmp_path / "results"
    return build


def test_page_and_mail_list(make):
    client, _ = make()
    assert "Triage Console" in client.get("/").text
    assert client.get("/api/info").json()["mails"] == 15
    mails = client.get("/api/mails").json()
    assert len(mails) == 15 and mails[0]["id"] == "w1-001" and mails[0]["note"]


def test_triage_pauses_for_review_and_scores_against_the_known_answer(make):
    client, results = make()
    data = client.post("/api/triage/w1-001").json()
    assert data["record"]["intent"] == "new_order" and data["flags"] == []
    assert data["gold"]["po_number"] == "LF-2291"
    assert data["scores"]["intent"] == 1.0 and data["scores"]["po_number"] == 0.0
    assert "<mail>" in data["model_sees"] and data["run"]["model"] == "claude-opus-5-5"

    bad = client.post(f"/api/review/{data['thread']}", json={"action": "edit",
                                                             "changes": {"urgency": "very"}})
    assert bad.status_code == 400  # a bad edit is refused and the review stays open

    done = client.post(f"/api/review/{data['thread']}", json={
        "action": "edit", "changes": {"po_number": "LF-2291"}, "note": "PO was in the subject"})
    body = done.json()
    assert body["decision"]["action"] == "edit"
    assert body["scores_after"]["po_number"] == 1.0
    saved = json.loads((results / "reviews.jsonl").read_text(encoding="utf-8"))
    assert saved["mail_id"] == "w1-001" and saved["via"] == "ui"
    assert client.post(f"/api/review/{data['thread']}", json={"action": "accept"}).status_code == 404


def test_unknown_mail_and_model_failure_are_clear_errors(make):
    client, _ = make()
    assert client.post("/api/triage/nope").status_code == 404

    def boom(_):
        raise RuntimeError("gateway exploded")

    client, _ = make(boom)
    res = client.post("/api/triage/w1-001")
    assert res.status_code == 502 and "gateway exploded" in res.json()["detail"]


def test_eval_runs_in_the_background_and_shows_up_in_the_runs_list(make):
    client, results = make(echo_gold)
    assert client.get("/api/runs").json() == []
    assert client.post("/api/eval").json()["total"] == 15
    for _ in range(200):
        status = client.get("/api/eval").json()
        if not status["running"]:
            break
        time.sleep(0.05)
    assert status["error"] is None and status["done"] == 15 and status["file"]

    runs = client.get("/api/runs").json()
    assert len(runs) == 1 and runs[0]["overall"] == 1.0 and runs[0]["mails"] == 15
    assert set(runs[0]["fields"]) >= {"intent", "items", "guardrail"}
    detail = client.get(f"/api/runs/{runs[0]['name']}").json()
    assert len(detail["rows"]) == 15 and detail["rows"][0]["gold"]["intent"] == "new_order"


def test_reviews_log_is_not_listed_as_a_run_and_paths_cannot_escape(make):
    client, results = make()
    client.post(f"/api/review/{client.post('/api/triage/w1-002').json()['thread']}",
                json={"action": "accept"})
    assert (results / "reviews.jsonl").exists()
    assert client.get("/api/runs").json() == []
    assert client.get("/api/runs/..%2Fsecret.jsonl").status_code == 404
