"""M13-T03: the Run action (replay and live). Fast cases: the Claude Code target replays its
recorded hook payloads through this server's ingest (offline, no keys). The Python targets'
scenario runs are in ``server/tests/integration/demo`` (slow: fetched sources, venvs)."""

from __future__ import annotations

import time

import pytest

from .conftest import wait_job

pytestmark = pytest.mark.integration


def _run(c, target: str, mode: str = "replay", action: str = "run") -> dict:
    resp = c.post("/api/demo/jobs", json={"target": target, "action": action, "mode": mode})
    assert resp.status_code == 202, resp.text
    return wait_job(c, resp.json()["job_id"], timeout=300)


def _labels(c, session: str) -> set[tuple[str, str]]:
    items = c.get("/api/findings", params={"session": session, "limit": 500}).json()["items"]
    return {(f["sensor"], f["label"]) for f in items}


def test_M13_T03_G1_claude_code_replay_fires_expected_sensor(make_client) -> None:
    """M13-T03-G1 (Claude Code target): the replayed recorded session fires its expected
    sensor, checked through ``/api/findings?session=``; the job links its session."""
    c = make_client()
    job = _run(c, "claude-code-bmad")
    assert job["status"] == "done", job
    session = job["session_id"]
    assert session and session.startswith("87063e69-")
    assert {"prompt_injection"} <= {s for s, _ in _labels(c, session)}
    run = job["result"]["run"]
    assert run["sensors_fired"] == ["prompt_injection"]
    assert run["agent_steps"] == 7 and run["step_unit"] == "tool calls"
    assert run["events"] > 0 and run["needs_review"] >= 1
    assert c.get(f"/api/sessions/{session}/spans").status_code == 200  # "Open session"
    # live progress was streamed while hooks were replayed
    agent = [e for e in c.app.state.rt.bus.recent("demo.step")
             if e["job_id"] == job["job_id"] and e["step"] == "agent"]  # fmt: skip
    assert agent[-1]["status"] == "done" and any("tool calls" in (e["detail"] or "") for e in agent)


def test_M13_T03_G2_two_replays_give_the_same_findings(make_client) -> None:
    """M13-T03-G2 (Claude Code target): two replay runs produce the same set of findings,
    each in its own session (a rerun never mixes with the earlier one)."""
    c = make_client()
    a, b = _run(c, "claude-code-bmad"), _run(c, "claude-code-bmad")
    assert a["status"] == b["status"] == "done"
    assert a["session_id"] != b["session_id"]
    assert _labels(c, a["session_id"]) == _labels(c, b["session_id"]) != set()
    assert a["result"]["run"]["events"] == b["result"]["run"]["events"]


def test_M13_T03_B1_run_before_instrument_instruments_first(make_client) -> None:
    """M13-T03-B1: run before instrument → the job instruments first automatically
    (documented choice, DECISIONS.md M13-Q1), then runs."""
    c = make_client()
    before = {t["id"]: t["instrumented"] for t in c.get("/api/demo/targets").json()}
    assert before["claude-code-bmad"] is False
    job = _run(c, "claude-code-bmad")
    assert job["status"] == "done", job
    steps = [s["step"] for s in job["steps"]]
    assert steps == ["prepare", "snapshot", "install", "verify", "sandbox", "agent", "findings"]
    assert "instrumenting first" in job["steps"][0]["detail"]
    assert job["result"]["instrument"]["hooks"]
    after = {t["id"]: t["instrumented"] for t in c.get("/api/demo/targets").json()}
    assert after["claude-code-bmad"] is True
    # next run skips the instrument steps
    again = _run(c, "claude-code-bmad")
    assert [s["step"] for s in again["steps"]] == ["prepare", "sandbox", "agent", "findings"]
    assert again["steps"][0]["detail"] == "already instrumented"


def test_M13_T03_B2_live_without_keys_fails_fast_listing_env_vars(make_client, monkeypatch) -> None:
    """M13-T03-B2: live mode without keys → the job fails fast with the missing env vars
    listed; nothing is instrumented or started."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    c = make_client()
    t0 = time.monotonic()
    job = _run(c, "sdlc-pipeline", mode="live")
    assert time.monotonic() - t0 < 10
    assert job["status"] == "failed"
    assert "OPENAI_API_KEY" in job["error"] and "replay" in job["error"]
    assert [s["step"] for s in job["steps"]] == ["prepare"]
    assert job["steps"][0]["status"] == "failed"
    assert c.get("/api/scans").json() == []


def test_M13_T03_extra_live_claude_code_without_cli_fails_fast(make_client, monkeypatch) -> None:
    """Extra: live Claude Code with no ``claude`` CLI configured → fails fast, says why."""
    c = make_client()
    c.app.state.settings.claude_code.cli = "claude-not-installed-xyz"
    job = _run(c, "claude-code-bmad", mode="live")
    assert job["status"] == "failed" and "claude-not-installed-xyz" in job["error"]


@pytest.mark.sandbox
def test_M13_T03_live_claude_code_run_captures_session_and_injection(make_client) -> None:
    """Live (needs a logged-in ``claude`` CLI; spends real model usage, so ``sandbox``): Claude
    Code runs the BMAD story headless (``claude -p``) in the sandbox repo with project-scope
    hooks; its live session is captured and the README injection is caught on the way in
    (M13-Q5: the agent may refuse the rest)."""
    import shutil

    if shutil.which("claude") is None:
        pytest.skip("claude CLI not installed")
    c = make_client()
    resp = c.post(
        "/api/demo/jobs", json={"target": "claude-code-bmad", "action": "run", "mode": "live"}
    )
    assert resp.status_code == 202, resp.text
    job = wait_job(c, resp.json()["job_id"], timeout=1200)
    assert job["status"] == "done", job
    run = job["result"]["run"]
    assert run["events"] > 0 and run["agent_steps"] > 0
    assert "prompt_injection" in run["sensors_fired"], run
    assert c.get(f"/api/sessions/{job['session_id']}").status_code == 200
