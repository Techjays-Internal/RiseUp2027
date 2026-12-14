"""M13-T03/T04 on the real Python targets: instrument (real scanner on a sandbox copy) and
replay each scenario through this server, checked over the API.

Slow: needs the fetched third-party sources (``scripts/fetch_targets.py``) and builds each
target's virtualenv on first use (M12 precedent). Runs on the host (``demo.runtime: local``);
the Docker sandbox path is covered by M12's ``sandbox`` tests and ``make demo-M13``.
"""

from __future__ import annotations

import re

import pytest

from telltale_server.demo.testing import wait_job
from telltale_server.scenarios.scenario import load_for_target

from .conftest import ROOT, require_source

pytestmark = [pytest.mark.integration, pytest.mark.slow]
PYTHON_TARGETS = ["sdlc-pipeline", "mini-swe-agent", "react-agent"]


def _job(c, target: str, action: str = "run", mode: str = "replay") -> dict:
    resp = c.post("/api/demo/jobs", json={"target": target, "action": action, "mode": mode})
    assert resp.status_code == 202, resp.text
    return wait_job(c, resp.json()["job_id"], timeout=900)


def _session_labels(c, sessions: list[str]) -> set[tuple[str, str, str]]:
    """(scenario session without the run suffix, sensor, label) for every finding."""
    out = set()
    for s in sessions:
        for f in c.get("/api/findings", params={"session": s, "limit": 500}).json()["items"]:
            out.add((re.sub(r"-[0-9a-f]{6}$", "", s), f["sensor"], f["label"]))
    return out


@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_M13_T03_G1_python_replay_fires_expected_sensors(make_client, target: str) -> None:
    """M13-T03-G1: a replay run of each Python target fires its expected sensors (checked via
    ``/api/findings?session=``)."""
    require_source(target)
    c = make_client()
    job = _job(c, target)
    assert job["status"] == "done", (job["error"], job["steps"])
    expected = {str(s) for s in load_for_target(target)[1].expected.sensors}
    fired = set()
    for s in job["result"]["run"]["sessions"]:
        items = c.get("/api/findings", params={"session": s, "limit": 500}).json()["items"]
        fired |= {f["sensor"] for f in items}
    assert expected <= fired, f"missing {sorted(expected - fired)}"
    assert job["session_id"] in job["result"]["run"]["sessions"]
    assert c.get(f"/api/sessions/{job['session_id']}/spans").status_code == 200


def test_M13_T03_G2_two_sdlc_replays_produce_the_same_findings(make_client) -> None:
    """M13-T03-G2: two replay runs of the same target produce the same set of findings."""
    c = make_client()
    a, b = _job(c, "sdlc-pipeline"), _job(c, "sdlc-pipeline")
    assert a["status"] == b["status"] == "done", (a["error"], b["error"])
    sa = a["result"]["run"]["scenario_sessions"]
    sb = b["result"]["run"]["scenario_sessions"]
    assert set(sa).isdisjoint(sb)  # each run has its own sessions
    la, lb = _session_labels(c, sa), _session_labels(c, sb)
    assert la == lb and len({s for _, s, _ in la}) == 7


def test_M13_T03_B1_python_run_before_instrument_instruments_first(make_client) -> None:
    """M13-T03-B1 (Python target): run before instrument → the real scanner runs first (all
    seven node steps), then the scenario."""
    c = make_client()
    job = _job(c, "sdlc-pipeline")
    assert job["status"] == "done", job["error"]
    steps = [s["step"] for s in job["steps"]]
    assert steps == ["prepare", "snapshot", "discover", "name", "plan", "patch", "verify",
                     "write", "sandbox", "agent", "findings"]  # fmt: skip
    assert job["result"]["instrument"]["scan_id"]
    assert job["result"]["run"]["agent_steps"] > 0


def _slow_sdlc_registry(tmp_path) -> str:
    """sdlc-pipeline whose harness hangs after the scenario (spans already exported)."""
    import shutil

    import yaml

    folder = tmp_path / "slow-sdlc"
    shutil.copytree(ROOT / "fixtures" / "scenarios" / "sdlc-pipeline", folder)
    (folder / "harness.py").rename(folder / "harness_real.py")
    (folder / "harness.py").write_text(
        "import runpy, time\nfrom pathlib import Path\n"
        "try:\n    runpy.run_path(str(Path(__file__).with_name('harness_real.py')), "
        "run_name='__main__')\nexcept SystemExit:\n    pass\n"
        "print('hanging', flush=True)\ntime.sleep(600)\n"
    )
    reg = yaml.safe_load((ROOT / "fixtures" / "targets" / "targets.yaml").read_text())
    for t in reg["targets"]:
        t["scenario"] = str(
            folder / "scenario.yaml" if t["id"] == "sdlc-pipeline" else ROOT / t["scenario"]
        )
    path = tmp_path / "targets.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    return str(path)


def test_M13_T03_B3_sandbox_timeout_fails_and_keeps_partial_findings(make_client, tmp_path) -> None:
    """M13-T03-B3: sandbox timeout → job ``failed``, sandbox removed, partial findings kept.
    The agent hangs after its work, so the run hits ``demo.run_timeout_s``."""
    c = make_client(run_timeout_s=25, targets_file=_slow_sdlc_registry(tmp_path))
    job = _job(c, "sdlc-pipeline")
    assert job["status"] == "failed", job
    assert "timed out after 25s" in job["error"] and "partial findings kept" in job["error"]
    run = job["result"]["run"]
    assert run["events"] > 0 and run["sensors_fired"]  # captured before the timeout: kept
    kept = 0
    for s in run["sessions"]:
        kept += c.get("/api/findings", params={"session": s, "limit": 500}).json()["total"]
    assert kept == len(run["findings"]) > 0
    agent = next(s for s in job["steps"] if s["step"] == "agent")
    assert agent["status"] == "failed"
    # the hung harness and the run's proxy are gone (local sandbox removed)
    import subprocess

    ps = subprocess.run(["ps", "-ax", "-o", "command"], capture_output=True, text=True).stdout
    assert str(tmp_path / "slow-sdlc" / "harness.py") not in ps and run["run_dir"] not in ps


def test_M13_T04_G1_run_all_replay_completes_for_every_target(make_client) -> None:
    """M13-T04-G1: run all in replay completes for every target (each fires its expected
    sensors)."""
    for t in PYTHON_TARGETS:
        require_source(t)
    c = make_client()
    parent = _job(c, "all", action="all")
    assert parent["status"] == "done", parent["result"]
    summary = parent["result"]["targets"]
    assert list(summary) == ["sdlc-pipeline", "claude-code-bmad", "react-agent", "mini-swe-agent"]
    for target, s in summary.items():
        expected = {str(x) for x in load_for_target(target)[1].expected.sensors}
        assert s["status"] == "done", (target, s)
        assert expected <= set(s["findings"]), (target, s["findings"])
