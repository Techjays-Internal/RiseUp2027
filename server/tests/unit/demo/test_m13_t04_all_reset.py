"""M13-T04: run all and reset. The real run-all over every target's scenario is in
``server/tests/integration/demo`` (slow); here the queueing/ordering logic runs on fake
actions and reset runs on the real actions."""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_core.contract import assert_matches_openapi
from telltale_server.scenarios.targets import load_registry

from .conftest import FakeActions, wait_job


def test_M13_T04_G1_run_all_instruments_then_runs_every_target_in_order(make_client) -> None:
    """M13-T04-G1 (orchestration): ``all`` instruments then runs each target in order, one
    child job per target, with overall progress on the parent job."""
    fake = FakeActions()
    c = make_client(fake)
    parent = c.post("/api/demo/jobs", json={"target": "all", "action": "all"}).json()
    assert len(parent["children"]) == 4
    done = wait_job(c, parent["job_id"])
    assert done["status"] == "done", done
    order = load_registry().ids()
    assert [s["step"] for s in done["steps"]] == order
    assert all(s["status"] == "done" for s in done["steps"])
    assert fake.calls == [(a, t, "replay") for t in order for a in ("instrument", "run")]
    for child_id, target in zip(done["children"], order, strict=True):
        child = c.get(f"/api/demo/jobs/{child_id}").json()
        assert child["target"] == target and child["parent_id"] == parent["job_id"]
        assert child["status"] == "done" and child["action"] == "all"
    assert set(done["result"]["targets"]) == set(order) and done["result"]["failed"] == []
    # progress for each card: every child job published its own steps
    events = c.app.state.rt.bus.recent("demo.step")
    for child_id in done["children"]:
        assert any(e["job_id"] == child_id and e["step"] == "agent" for e in events)


def test_M13_T04_G1_run_all_respects_configured_order(make_client) -> None:
    """Extra: ``demo.order`` sets the run-all order."""
    fake = FakeActions()
    c = make_client(fake, order=["react-agent", "sdlc-pipeline"])
    done = wait_job(
        c, c.post("/api/demo/jobs", json={"target": "all", "action": "all"}).json()["job_id"]
    )
    assert [s["step"] for s in done["steps"]] == ["react-agent", "sdlc-pipeline"]


def test_M13_T04_B1_one_failing_target_does_not_stop_the_others(make_client) -> None:
    """M13-T04-B1: one target failing does not stop the others; the summary shows it."""
    fake = FakeActions()
    fake.fail["react-agent"] = "agent crashed in step 2"
    c = make_client(fake)
    done = wait_job(
        c, c.post("/api/demo/jobs", json={"target": "all", "action": "all"}).json()["job_id"]
    )
    assert done["status"] == "failed"
    assert done["error"] == "1 of 4 targets failed: react-agent"
    summary = done["result"]["targets"]
    assert summary["react-agent"]["status"] == "failed"
    assert summary["react-agent"]["error"] == "agent crashed in step 2"
    assert [t for t, s in summary.items() if s["status"] == "done"] == [
        "sdlc-pipeline", "claude-code-bmad", "mini-swe-agent"
    ]  # fmt: skip
    step = next(s for s in done["steps"] if s["step"] == "react-agent")
    assert step["status"] == "failed" and "crashed" in step["detail"]
    assert ("run", "mini-swe-agent", "replay") in fake.calls  # ran after the failure
    # every target is free again
    assert c.get("/api/demo/targets").json()[0]["active_job"] is None


def test_M13_T04_G2_reset_returns_dashboard_to_empty_state(make_client) -> None:
    """M13-T04-G2: reset returns the dashboard to an empty state: no events, findings,
    sessions, scans or endpoints; targets back to their pinned snapshot (sandboxes gone)."""
    c = make_client()  # real actions
    job = wait_job(
        c,
        c.post("/api/demo/jobs", json={"target": "claude-code-bmad", "action": "run"}).json()[
            "job_id"
        ],
    )
    assert job["status"] == "done"
    assert c.get("/api/overview").json()["events_captured"] > 0
    work = Path(c.app.state.settings.demo.work_dir)
    assert (work / "targets" / "claude-code-bmad").is_dir()
    resp = c.post("/api/demo/reset", json={})
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, "/api/demo/reset", method="post")
    body = resp.json()
    assert body["reset"] is True and body["sandboxes_removed"] == ["claude-code-bmad"]
    ov = c.get("/api/overview").json()
    assert ov["events_captured"] == 0 and ov["needs_review"] == 0 and ov["findings_open"] == 0
    assert ov["findings_by_sensor"] == {} and ov["input_tokens"] == 0
    assert c.get("/api/findings").json()["items"] == []
    assert c.get("/api/sessions").json()["items"] == []
    assert c.get("/api/endpoints").json() == [] and c.get("/api/scans").json() == []
    assert not (work / "targets").exists()
    assert not any(t["instrumented"] for t in c.get("/api/demo/targets").json())
    assert c.get(f"/api/demo/jobs/{job['job_id']}").status_code == 404


def test_M13_T04_extra_reset_can_keep_scans(make_client) -> None:
    """Extra: ``keep_scans`` keeps scan history and endpoints, clears captured data."""
    from datetime import UTC, datetime

    from telltale_core.models import EndpointRecord, ScanReport

    c = make_client(FakeActions())
    st = c.app.state.rt.storage
    ep = EndpointRecord(
        endpoint_id="ep_abc123", repo_id="r", name="r › x", position="outlet", kind="tool"
    )
    now = datetime.now(UTC)
    st.insert_scan(
        ScanReport(
            scan_id="sc_1", repo_id="r", commit_sha="a", type="full", status="succeeded",
            started_at=now, endpoints=[ep],
        )
    )  # fmt: skip
    st.upsert_endpoint(ep)
    body = c.post("/api/demo/reset", json={"keep_scans": True}).json()
    assert body["reset"] and "scans" not in body["removed"]
    assert len(c.get("/api/scans").json()) == 1 and len(c.get("/api/endpoints").json()) == 1
    c.post("/api/demo/reset", json={})
    assert c.get("/api/scans").json() == [] and c.get("/api/endpoints").json() == []


@pytest.mark.parametrize("body", [None, {}])
def test_M13_T04_extra_reset_body_optional(make_client, body) -> None:
    """Extra: reset accepts no body (contract: requestBody optional)."""
    c = make_client(FakeActions())
    resp = c.post("/api/demo/reset") if body is None else c.post("/api/demo/reset", json=body)
    assert resp.status_code == 200 and resp.json()["reset"] is True
