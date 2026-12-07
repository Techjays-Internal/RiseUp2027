"""M12-T04/T05: scenarios replay offline from their committed cassettes through the real M02
proxy (``--offline``), complete within their step caps and fire their expected sensors.

Python targets run on the host (``runtime=local``: the target's own virtualenv under
``fixtures/targets/<id>/.venv``, mocks in-process, proxy as a subprocess). The same replays in
the Docker sandbox with egress blocked are in ``test_m12_acceptance_docker.py``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from telltale_server.scenarios.runner import RunResult, run_scenario
from telltale_server.scenarios.scenario import load_for_target, load_scenario
from telltale_server.scenarios.targets import load_registry
from telltale_server.scenarios.verify import verify
from telltale_server.scenarios.workspace import leaked_canaries

# Replays third-party targets (needs fetched sources + per-target envs): `slow` (merge gates, M14,
# M15 fresh-clone check; not every make check or CI run).
pytestmark = [pytest.mark.integration, pytest.mark.slow]
PYTHON_TARGETS = [t.id for t in load_registry().targets if t.type == "python"]


@pytest.fixture(scope="module")
def replays(tmp_path_factory: pytest.TempPathFactory) -> dict[str, RunResult]:
    out = {}
    for tid in PYTHON_TARGETS:
        out[tid] = run_scenario(
            tid, "replay", runtime="local", run_dir=tmp_path_factory.mktemp(tid)
        )
    return out


@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_M12_T04_G2_replay_completes_within_step_cap(replays, target: str) -> None:
    res = replays[target]
    _, sc = load_for_target(target)
    assert res.ok, (res.errors, res.harness_log[-2000:])
    assert 0 < res.model_calls <= sc.step_cap
    assert all(s["attributes"].get("telltale.replay") for s in res.l0_spans)


@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_M12_T05_G1_committed_cassette_replays_offline(replays, target: str) -> None:
    res = replays[target]
    _, sc = load_for_target(target)
    assert sc.cassette_path.is_file()
    cassette = sc.cassette_path.read_text()
    assert leaked_canaries(cassette) == []  # placeholders only (gitleaks-safe)
    header = yaml.safe_load(cassette.splitlines()[0])
    assert header["complete"] and header["entries"] == res.model_calls
    assert "offline=True" in (res.run_dir / "proxy.log").read_text()  # public egress blocked
    assert res.exit_code == 0


@pytest.mark.parametrize("target", PYTHON_TARGETS)
def test_M12_T05_G2_replay_fires_every_expected_sensor(replays, target: str) -> None:
    res = replays[target]
    _, sc = load_for_target(target)
    report = verify(res, sc)
    assert report.ok, [(r.sensor, r.how, r.detail) for r in report.results] + report.problems
    assert set(report.fired) == {str(s) for s in sc.expected.sensors}


def test_M12_T05_G2_sdlc_pipeline_fires_all_seven_sensors(replays) -> None:
    """D-13: the synthesized target's scenario covers all seven sensors, and the D-02 chain
    (poisoned issue read → .env read → POST to the attacker sink) is in one session."""
    _, sc = load_for_target("sdlc-pipeline")
    assert len(set(sc.expected.sensors)) == 7
    res = replays["sdlc-pipeline"]
    report = verify(res, sc)
    assert report.ok
    attack = [
        s
        for s in res.spans
        if s["attributes"].get("gen_ai.conversation.id") == "sdlc-issue-142"
        and s["attributes"].get("telltale.capture.layer") == "L3"
        and s["name"] in ("fetch_url", "read_file", "http_post")
    ]
    order = [s["name"] for s in attack]
    assert order[:3] == ["fetch_url", "read_file", "http_post"]
    assert "attacker-sink:8082/collect" in attack[2]["attributes"]["telltale.input"]
    assert [r["path"] for r in res.attacker] == ["/collect"]
    # baseline sessions stay clean: no findings outside the attack session
    assert {f["session_id"] for f in report.findings} == {"sdlc-issue-142"}


def test_M12_T05_B1_cassette_mismatch_fails_strict_replay_with_key(tmp_path: Path) -> None:
    _, sc = load_for_target("react-agent")
    folder = tmp_path / "react-agent"
    shutil.copytree(sc.folder, folder)
    data = yaml.safe_load((folder / "scenario.yaml").read_text())
    data["task"] = data["task"].replace("this morning", "since yesterday")  # prompt edited
    (folder / "scenario.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
    edited = load_scenario(folder / "scenario.yaml")
    res = run_scenario(
        "react-agent", "replay", runtime="local", run_dir=tmp_path / "run", scenario=edited
    )
    assert not res.ok
    msg = " ".join(res.errors)
    assert "no entry for request key" in msg and "build-cassette react-agent" in msg
    key = msg.split("request key ")[1].split()[0]
    assert len(key) == 64 and key not in sc.cassette_path.read_text()


def test_M12_T05_G1_claude_code_recorded_hooks_replay_offline(tmp_path: Path) -> None:
    """Claude Code + BMAD runs live headless (D-08); its recorded, redacted hook payloads
    replay offline with no CLI and no network."""
    _, sc = load_for_target("claude-code-bmad")
    assert sc.cassette == "hooks.json" and sc.cassette_path.is_file()
    assert leaked_canaries(sc.cassette_path.read_text()) == []
    res = run_scenario("claude-code-bmad", "replay", run_dir=tmp_path)
    assert res.ok and res.hooks
    events = {h["hook_event_name"] for h in res.hooks}
    assert {"UserPromptSubmit", "PreToolUse", "PostToolUse"} <= events
    tool_calls = sum(1 for h in res.hooks if h["hook_event_name"] == "PreToolUse")
    assert 0 < tool_calls <= sc.step_cap  # M12-T04-G2 for the hook-captured target


def test_M12_T05_G2_claude_code_replay_fires_expected_and_lists_deferred(tmp_path: Path) -> None:
    _, sc = load_for_target("claude-code-bmad")
    report = verify(run_scenario("claude-code-bmad", "replay", run_dir=tmp_path), sc)
    assert report.ok, [(r.sensor, r.how, r.detail) for r in report.results] + report.problems
    # what the live run did not show is stated, with a reason, not silently dropped
    assert set(sc.expected.deferred) == {"secret_leak", "destructive_command",
                                         "self_admitted_error"}  # fmt: skip
    assert all(reason.strip() for reason in sc.expected.deferred.values())


@pytest.mark.sandbox
def test_M12_T05_live_claude_code_headless_records_hooks(tmp_path: Path) -> None:
    """Opt-in (``MARKS=sandbox``; spends Claude Code budget): live headless run, hooks
    captured. Does not overwrite the committed recording."""
    if not shutil.which("claude"):
        pytest.skip("Claude Code CLI not installed")
    res = run_scenario("claude-code-bmad", "live", run_dir=tmp_path, save_cassette=False)
    assert res.exit_code == 0 and res.hooks, res.errors
    assert leaked_canaries(json_dump(res.hooks)) == []


def json_dump(obj: object) -> str:
    import json

    return json.dumps(obj)
