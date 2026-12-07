"""Cross-module seam: demo job (M13) → instrument (M07/M08 scanner, or M11 hooks) → scenario
run in replay (M12 runner, M02 proxy cassette) → ingest (M03) → sensors (M04/M06) → findings
over the REST API (M09), all through a real server.

A ``run`` job on a target that isn't instrumented instruments it first (M13-Q1), so one job
exercises scan → run → findings. The Claude Code target needs no fetched source (fast); the
Python target needs its pinned source (``slow``).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from telltale_core.contract import assert_matches_openapi
from telltale_server.app import create_app
from telltale_server.app.testing import down_decide_client
from telltale_server.demo.testing import demo_settings, wait_job
from telltale_server.scenarios.scenario import load_for_target
from telltale_server.scenarios.targets import load_registry


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = demo_settings(tmp_path, "seam")
    with TestClient(create_app(settings, decide=down_decide_client(settings))) as c:
        yield c


def _get(c: TestClient, path: str, **params: Any) -> Any:
    resp = c.get(path, params=params)
    assert resp.status_code == 200, resp.text
    assert_matches_openapi(resp, path)
    return resp.json()


def _run_job(c: TestClient, target: str, timeout: float) -> dict[str, Any]:
    resp = c.post("/api/demo/jobs", json={"target": target, "action": "run", "mode": "replay"})
    assert resp.status_code == 202, resp.text
    assert_matches_openapi(resp, "/api/demo/jobs", "post")
    job = wait_job(c, resp.json()["job_id"], timeout=timeout)
    assert job["status"] == "done", job
    return job


def _findings_over_api(c: TestClient, job: dict[str, Any]) -> set[str]:
    sessions = job["result"]["run"]["sessions"]
    assert job["session_id"] in sessions
    fired: set[str] = set()
    for sid in sessions:
        page = _get(c, "/api/findings", session=sid, limit=500)
        fired |= {f["sensor"] for f in page["items"]}
        detail = _get(c, f"/api/sessions/{sid}")
        assert sum(detail["findings_by_sensor"].values()) == page["total"]
    return fired


def test_seam_demo_claude_code_job_instruments_runs_and_findings_over_api(
    client: TestClient,
) -> None:
    """Claude Code + BMAD: run job → hooks installed in the sandbox repo → recorded session
    replayed through hook ingest → the expected injection finding is served by the API."""
    job = _run_job(client, "claude-code-bmad", timeout=120)
    steps = [s["step"] for s in job["steps"]]
    assert steps.index("install") < steps.index("agent")  # instrumented first (M13-Q1)
    targets = {t["id"]: t for t in _get(client, "/api/demo/targets")}
    assert targets["claude-code-bmad"]["instrumented"] is True
    expected = {str(s) for s in load_for_target("claude-code-bmad")[1].expected.sensors}
    assert expected <= _findings_over_api(client, job)
    ov = _get(client, "/api/overview")
    assert ov["events_captured"] > 0 and ov["needs_review"] >= 1


@pytest.mark.slow
def test_seam_demo_python_job_scans_runs_and_findings_over_api(client: TestClient) -> None:
    """react-agent: run job → real scanner on the sandbox copy (scan + endpoints stored) →
    scenario replayed → every expected sensor's finding is served by the API."""
    t = load_registry().get("react-agent")
    if not t.src_dir().is_dir():
        pytest.skip("react-agent not fetched: uv run python scripts/fetch_targets.py react-agent")
    job = _run_job(client, "react-agent", timeout=600)
    ins = job["result"]["instrument"]
    scans = _get(client, "/api/scans")
    assert any(s["scan_id"] == ins["scan_id"] for s in scans), (ins, scans)
    _get(client, f"/api/scans/{ins['scan_id']}")
    endpoints = _get(client, "/api/endpoints")
    assert len([e for e in endpoints if not e["endpoint_id"].startswith("uf_")]) >= 1
    expected = {str(s) for s in load_for_target("react-agent")[1].expected.sensors}
    assert expected <= _findings_over_api(client, job)
