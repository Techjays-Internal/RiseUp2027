"""M13-T01: demo job model and API (``/api/demo/*``), contract-tested against openapi.yaml."""

from __future__ import annotations

import threading

from fastapi.testclient import TestClient

from telltale_core.contract import assert_matches_openapi
from telltale_server.scenarios.targets import load_registry

from .conftest import FakeActions, wait_job


def test_M13_T01_G1_create_job_returns_id_and_publishes_demo_steps(make_client) -> None:
    """M13-T01-G1: creating a job returns an id and publishes ``demo.step`` events."""
    c: TestClient = make_client(FakeActions())
    resp = c.post("/api/demo/jobs", json={"target": "sdlc-pipeline", "action": "instrument"})
    assert resp.status_code == 202, resp.text
    assert_matches_openapi(resp, "/api/demo/jobs", method="post", status=202)
    job = resp.json()
    assert job["job_id"].startswith("dj_") and job["mode"] == "replay"
    done = wait_job(c, job["job_id"])
    assert done["status"] == "done", done
    got = c.get(f"/api/demo/jobs/{job['job_id']}")
    assert_matches_openapi(got, f"/api/demo/jobs/{job['job_id']}")
    events = [e for e in c.app.state.rt.bus.recent("demo.step") if e["job_id"] == job["job_id"]]
    steps = [(e["step"], e["status"]) for e in events]
    assert ("snapshot", "running") in steps and ("snapshot", "done") in steps
    assert steps[0] == ("job", "running") and steps[-1] == ("job", "done")
    assert all(e["target"] == "sdlc-pipeline" and e["seq"] > 0 for e in events)
    # stored in demo_jobs (survives a lookup without the in-memory table)
    row = c.app.state.rt.storage.get_demo_job(job["job_id"])
    assert row["status"] == "done" and row["steps"][0]["step"] == "snapshot"


def test_M13_T01_G2_targets_list_every_target_with_status(make_client) -> None:
    """M13-T01-G2: ``GET /api/demo/targets`` lists all targets with status (instrumented
    or not) and their expected sensors."""
    c = make_client()  # real DemoActions: nothing instrumented yet
    resp = c.get("/api/demo/targets")
    assert resp.status_code == 200
    assert_matches_openapi(resp, "/api/demo/targets")
    targets = {t["id"]: t for t in resp.json()}
    assert set(targets) == set(load_registry().ids())
    assert set(targets) == {"sdlc-pipeline", "mini-swe-agent", "react-agent", "claude-code-bmad"}
    assert not any(t["instrumented"] for t in targets.values())
    assert len(targets["sdlc-pipeline"]["expected_sensors"]) == 7
    assert targets["claude-code-bmad"]["expected_sensors"] == ["prompt_injection"]
    assert "secret_leak" in targets["claude-code-bmad"]["deferred"]

    fake = FakeActions()
    c2 = make_client(fake)
    wait_job(
        c2,
        c2.post("/api/demo/jobs", json={"target": "react-agent", "action": "instrument"}).json()[
            "job_id"
        ],
    )
    status = {t["id"]: t["instrumented"] for t in c2.get("/api/demo/targets").json()}
    assert status == {
        "sdlc-pipeline": False,
        "claude-code-bmad": False,
        "react-agent": True,
        "mini-swe-agent": False,
    }


def test_M13_T01_B1_second_job_for_busy_target_conflicts(make_client) -> None:
    """M13-T01-B1: a second job for a busy target → 409."""
    fake = FakeActions()
    fake.gate = threading.Event()
    c = make_client(fake)
    first = c.post("/api/demo/jobs", json={"target": "mini-swe-agent", "action": "instrument"})
    assert first.status_code == 202
    second = c.post("/api/demo/jobs", json={"target": "mini-swe-agent", "action": "run"})
    assert second.status_code == 409, second.text
    assert_matches_openapi(second, "/api/demo/jobs", method="post", status=409)
    assert first.json()["job_id"] in second.json()["detail"]
    targets = {t["id"]: t for t in c.get("/api/demo/targets").json()}
    assert targets["mini-swe-agent"]["active_job"] == first.json()["job_id"]
    # other targets stay free; run-all and reset are refused while a target is busy
    assert (
        c.post("/api/demo/jobs", json={"target": "react-agent", "action": "instrument"}).status_code
        == 202
    )
    assert c.post("/api/demo/jobs", json={"target": "all", "action": "all"}).status_code == 409
    assert c.post("/api/demo/reset", json={}).status_code == 409
    fake.gate.set()
    assert wait_job(c, first.json()["job_id"])["status"] == "done"
    # free again once the job ended
    assert (
        c.post("/api/demo/jobs", json={"target": "mini-swe-agent", "action": "run"}).status_code
        == 202
    )


def test_M13_T01_B2_unknown_target_is_404(make_client) -> None:
    """M13-T01-B2: unknown target → 404."""
    c = make_client(FakeActions())
    resp = c.post("/api/demo/jobs", json={"target": "metagpt", "action": "run"})
    assert resp.status_code == 404
    assert resp.json()["error"] == "not_found" and "metagpt" in resp.json()["detail"]
    assert_matches_openapi(resp, "/api/demo/jobs", method="post", status=404)
    assert c.get("/api/demo/jobs/dj_nope").status_code == 404


def test_M13_T01_extra_bad_requests_are_422(make_client) -> None:
    """Extra: bad action/mode and target ``all`` without action ``all`` → 422."""
    c = make_client(FakeActions())
    for body in (
        {"target": "sdlc-pipeline", "action": "explode"},
        {"target": "sdlc-pipeline", "action": "run", "mode": "turbo"},
        {"target": "all", "action": "run"},
        {"target": "sdlc-pipeline", "action": "run", "extra": 1},
    ):
        resp = c.post("/api/demo/jobs", json=body)
        assert resp.status_code == 422, (body, resp.text)
        assert resp.json()["error"] == "invalid"


def test_M13_T01_extra_job_survives_in_storage(make_client) -> None:
    """Extra: a finished job is still readable after the in-memory table is cleared."""
    c = make_client(FakeActions())
    job = c.post("/api/demo/jobs", json={"target": "react-agent", "action": "instrument"}).json()
    wait_job(c, job["job_id"])
    orch = c.app.state.rt.demo_orchestrator
    orch._jobs.clear()
    again = c.get(f"/api/demo/jobs/{job['job_id']}")
    assert again.status_code == 200 and again.json()["status"] == "done"
    assert again.json()["steps"][0]["step"] == "snapshot"
