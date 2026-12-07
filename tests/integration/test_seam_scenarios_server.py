"""Cross-module seam: demo scenarios (M12) -> M02 proxy replay -> running server (M09) ->
ingest (M03, incl. proxy/SDK pairing) -> sensors (M04 + M06 with the real decision service).

Each Python demo target's scenario is replayed offline (scripted cassette, D-08) and its
complete OTLP export — SDK spans and proxy L0 spans together — is sent to the live server, as
the collector would. Every sensor the scenario expects must raise an alert in the server
(token counter included: the scenario's own baseline sessions are the history). The Claude
Code target's recorded hook payloads go through hook ingest.
"""

from __future__ import annotations

import contextlib
from pathlib import Path
from typing import Any

import httpx
import pytest

from telltale_server.app.main import create_app
from telltale_server.app.testing import LiveServer, settings_for, wait_for
from telltale_server.scenarios.runner import run_scenario
from telltale_server.scenarios.scenario import load_for_target

ROOT = Path(__file__).resolve().parents[2]
PYTHON_TARGETS = ["sdlc-pipeline", "mini-swe-agent", "react-agent"]


@pytest.fixture()
def server(tmp_path: Path, decision_url):
    url, _ = decision_url
    settings = settings_for(
        tmp_path / "scenarios.duckdb",
        extra={"models": {"decision": {"url": url, "timeout_s": 5.0}}},
    )
    with LiveServer(create_app(settings)) as live:
        yield live


def _sensors_raised(url: str) -> set[str]:
    page = httpx.get(f"{url}/api/findings", params={"limit": 500}).json()
    return {f["sensor"] for f in page["items"]}


def _require_source(target: str) -> None:
    from telltale_server.scenarios.runner import ScenarioRunError
    from telltale_server.scenarios.targets import load_registry

    tgt = load_registry().get(target)
    src = ROOT / "fixtures" / "targets" / target / "src"
    if getattr(tgt, "source", None) != "local" and not src.is_dir():
        pytest.skip(f"{target} source not fetched: uv run python scripts/fetch_targets.py {target}")
    _ = ScenarioRunError


# Slow: needs fetched third-party sources and per-target environments; run at merge gates,
# in M14 evals and M15's fresh-clone check (not in every `make check`/CI run).
@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_scenario_replay_raises_expected_alerts_in_server(
    server, target: str, tmp_path: Path, seed_endpoints
) -> None:
    _require_source(target)
    _, scenario = load_for_target(target)
    result = run_scenario(
        target, "replay", runtime="local", run_dir=tmp_path / "run", save_cassette=False
    )
    assert result.ok, (result.errors, result.harness_log[-1500:])
    assert result.otlp["resourceSpans"], "scenario exported no spans"

    # The demo's Instrument step (scan) loads the target's endpoints before the run.
    manifest = ROOT / "fixtures" / "scenarios" / target / "telltale.yaml"
    if manifest.is_file():
        seed_endpoints(server.app.state.rt.storage, manifest)
    resp = httpx.post(f"{server.url}/ingest/otlp", json=result.otlp, timeout=60)
    assert resp.status_code == 200, resp.text

    expected = set(scenario.expected.sensors)

    def raised_all() -> bool:
        return expected <= _sensors_raised(server.url)

    with contextlib.suppress(Exception):  # report exactly what is missing below
        wait_for(raised_all, timeout=60, interval=0.5)
    raised = _sensors_raised(server.url)
    assert expected <= raised, (
        f"{target}: missing {sorted(expected - raised)} (got {sorted(raised)})"
    )


@pytest.mark.slow
@pytest.mark.integration
def test_claude_code_recorded_session_through_server(server, tmp_path: Path) -> None:
    _, scenario = load_for_target("claude-code-bmad")
    result = run_scenario(
        "claude-code-bmad",
        "replay",
        runtime="local",
        run_dir=tmp_path / "run",
        save_cassette=False,
    )
    assert result.hooks, "no recorded hook payloads"
    resp = httpx.post(f"{server.url}/ingest/hook", json=result.hooks, timeout=60)
    assert resp.status_code in (200, 202), resp.text
    expected: set[Any] = set(scenario.expected.sensors)
    wait_for(lambda: expected <= _sensors_raised(server.url), timeout=60, interval=0.5)
