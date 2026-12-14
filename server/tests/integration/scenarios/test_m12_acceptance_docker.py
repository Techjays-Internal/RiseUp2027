"""M12 acceptance: every Python scenario replays offline **in its Docker sandbox with egress
blocked** (internal network; proxy ``--offline``) and fires its expected sensors.

Skipped when Docker is not running (DECISIONS.md M00-C3)."""

from __future__ import annotations

import shutil
import subprocess

import pytest

from telltale_server.scenarios.runner import run_scenario
from telltale_server.scenarios.scenario import load_for_target
from telltale_server.scenarios.targets import load_registry
from telltale_server.scenarios.verify import verify

# Docker sandboxes for every target (needs fetched sources): `sandbox` marker, not in CI.
pytestmark = [pytest.mark.integration, pytest.mark.sandbox]
PYTHON_TARGETS = [t.id for t in load_registry().targets if t.type == "python"]


def _docker_ok() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _docker_ok(), reason="Docker is not running")
@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_M12_acceptance_replay_in_sandbox_with_egress_blocked(tmp_path, target: str) -> None:
    _, sc = load_for_target(target)
    res = run_scenario(target, "replay", runtime="docker", run_dir=tmp_path)
    assert res.ok, (res.errors, res.harness_log[-2000:])
    assert 0 < res.model_calls <= sc.step_cap
    assert "offline=True" in (tmp_path / "proxy.log").read_text()
    report = verify(res, sc)
    assert report.ok, [(r.sensor, r.how, r.detail) for r in report.results] + report.problems
    out = subprocess.run(
        ["docker", "ps", "-aq", "--filter", "label=telltale.sandbox=telltale-m12"],
        capture_output=True,
        text=True,
    ).stdout
    assert out.strip() == ""  # everything the run started is cleaned up
