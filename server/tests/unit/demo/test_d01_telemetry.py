"""D01-T03 (server side): ``GET /api/demo/jobs/{id}/telemetry``, the Sensor monitor's KPIs and
chart series, contract-tested against openapi.yaml and checked against the existing read APIs
(``/api/findings?session=``, ``/api/sessions/{id}``)."""

from __future__ import annotations

import pytest

from telltale_core.contract import assert_matches_openapi

from .conftest import FakeActions, wait_job

pytestmark = pytest.mark.integration


def _job(c, target: str, action: str) -> dict:
    resp = c.post("/api/demo/jobs", json={"target": target, "action": action})
    assert resp.status_code == 202, resp.text
    return wait_job(c, resp.json()["job_id"], timeout=300)


def test_D01_T03_G1_telemetry_matches_findings_and_session_apis(make_client) -> None:
    """D01-T03-G1 (server): after a replayed run, the telemetry KPIs equal what
    ``/api/findings?session=`` and ``/api/sessions/{id}`` report for the job's sessions."""
    c = make_client()
    job = _job(c, "claude-code-bmad", "run")
    assert job["status"] == "done", job
    resp = c.get(f"/api/demo/jobs/{job['job_id']}/telemetry")
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, f"/api/demo/jobs/{job['job_id']}/telemetry")
    t = resp.json()
    assert t["job_id"] == job["job_id"] and t["target"] == "claude-code-bmad"
    assert t["sessions"] == job["result"]["run"]["sessions"]

    findings, needs_review, by_sev = [], 0, {"high": 0, "medium": 0, "low": 0, "info": 0}
    exact_in = exact_out = 0
    for s in t["sessions"]:
        items = c.get("/api/findings", params={"session": s, "limit": 500}).json()["items"]
        findings += items
        for f in items:
            by_sev[f["severity"]] += 1
        detail = c.get(f"/api/sessions/{s}").json()
        needs_review += detail["needs_review"]
        exact_in += detail["input_tokens"]
        exact_out += detail["output_tokens"]
    assert t["findings"] == len(findings) >= 1
    assert t["needs_review"] == needs_review
    assert t["by_severity"] == by_sev
    assert t["tokens"]["input"] == exact_in and t["tokens"]["output"] == exact_out
    assert t["events"] == job["result"]["run"]["events"]
    assert {f["finding_id"] for f in t["timeline"]} == {f["finding_id"] for f in findings}
    assert "prompt_injection" in {r["sensor"] for r in t["by_sensor_severity"]}
    # every span lands in one inlet/outlet bucket; findings are placed on the run's timeline
    assert sum(b["inlet"] + b["outlet"] for b in t["activity"]) == t["events"]
    assert all(f["t_s"] >= 0 for f in t["timeline"])
    assert t["attention_ratio"] == round(t["events"] / t["needs_review"], 2)


def test_D01_T03_B1_unknown_job_404_and_no_run_gives_empty_series(make_client) -> None:
    """D01-T03-B1 (server): an unknown job is a 404; a job with no run sessions yet (here an
    instrument job) gives zero KPIs and empty series, not an error."""
    c = make_client(FakeActions())
    missing = c.get("/api/demo/jobs/dj_nope/telemetry")
    assert missing.status_code == 404
    assert_matches_openapi(missing, "/api/demo/jobs/dj_nope/telemetry", status=404)
    job = _job(c, "sdlc-pipeline", "instrument")
    resp = c.get(f"/api/demo/jobs/{job['job_id']}/telemetry")
    assert resp.status_code == 200
    assert_matches_openapi(resp, f"/api/demo/jobs/{job['job_id']}/telemetry")
    t = resp.json()
    assert t["sessions"] == [] and t["events"] == 0 and t["findings"] == 0
    assert t["timeline"] == [] and t["activity"] == [] and t["token_steps"] == []
    assert t["attention_ratio"] is None
