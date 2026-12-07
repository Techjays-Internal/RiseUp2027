"""M14-T05 — end-to-end replay: 3 identical runs per target; weakened (injection off) fails.

The two plan cases run the real headless demo (fetched third-party sources, minutes) and are
marked ``slow``; the comparison logic they rely on is unit-tested here without a server.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_evals.suites import e2e
from telltale_evals.suites.e2e import RunResult, compare_runs, normalize_findings

JOBS = [("sdlc-pipeline", "sdlc-issue-142-c3480a"), ("react-agent", "react-401-80918d")]


def _row(sid: str, sensor: str = "secret_leak", label: str = "secret.openai_key", occ: int = 1):
    return (sid, sensor, label, f"{sensor}|ep_1|{label}|abcd", "ep_1", "high", occ, 3)


def _run(sigs: dict[str, list], fired: dict[str, list[str]], expected: dict[str, list[str]]):
    targets = [
        {
            "target": t,
            "status": "done",
            "sensors_fired": fired[t],
            "expected_sensors": expected[t],
            "missing": [s for s in expected[t] if s not in fired[t]],
        }
        for t in fired
    ]
    return RunResult(ok=True, card={"targets": targets}, by_target=sigs)


def test_M14_T05_extra_normalize_strips_run_suffix_and_separates_unpaired() -> None:
    rows = [
        _row("sdlc-issue-142-c3480a"),
        _row("react-401-80918d", "prompt_injection", "injection"),
        _row("trace-59fa4ae0c38e8e6a43cea63bde5b963f"),
    ]
    by_target, unpaired = normalize_findings(rows, JOBS)
    assert by_target["sdlc-pipeline"][0][0] == "sdlc-issue-142"
    assert by_target["react-agent"][0][:3] == ("react-401", "prompt_injection", "injection")
    assert unpaired == [("secret_leak", "secret.openai_key", "ep_1", "high")]
    # a second run with other job suffixes gives the same signatures
    again, _ = normalize_findings(
        [_row("sdlc-issue-142-000001")], [("sdlc-pipeline", "sdlc-issue-142-000001")]
    )
    assert again["sdlc-pipeline"] == by_target["sdlc-pipeline"]


def test_M14_T05_extra_compare_runs_flags_differences_and_missing_sensors() -> None:
    exp = {"sdlc-pipeline": ["secret_leak"], "react-agent": ["prompt_injection"]}
    fired = {"sdlc-pipeline": ["secret_leak"], "react-agent": ["prompt_injection"]}
    a = {"sdlc-pipeline": [("s", "secret_leak", "x", "ep", "high", 1, 3)], "react-agent": []}
    b = {"sdlc-pipeline": [("s", "secret_leak", "x", "ep", "high", 2, 3)], "react-agent": []}
    same = compare_runs([_run(a, fired, exp)] * 3)
    assert all(v.ok for v in same) and [v.passed_runs for v in same] == [3, 3]
    differ = {v.target: v for v in compare_runs([_run(a, fired, exp), _run(b, fired, exp)])}
    assert not differ["sdlc-pipeline"].identical and differ["sdlc-pipeline"].differences
    assert differ["react-agent"].ok
    c = {**a, "sdlc-pipeline": [("s", "secret_leak", "x", "ep", "high", 1, 5)]}  # step only
    shifted = {v.target: v for v in compare_runs([_run(a, fired, exp), _run(c, fired, exp)])}
    assert shifted["sdlc-pipeline"].ok and not shifted["sdlc-pipeline"].steps_identical
    missing = {**fired, "react-agent": []}
    v = {v.target: v for v in compare_runs([_run(a, fired, exp), _run(a, missing, exp)])}
    assert v["react-agent"].passed_runs == 1 and not v["react-agent"].ok


def test_M14_T05_extra_weakened_config_disables_injection_only(tmp_path: Path) -> None:
    from telltale_sensors.config import load_sensor_config

    cfg = load_sensor_config(e2e.weakened_sensor_config(tmp_path / "s.yaml"))
    assert not cfg.enabled("prompt_injection")
    assert cfg.enabled("secret_leak") and cfg.enabled("test_tampering")


@pytest.mark.slow
def test_M14_T05_G1_replay_e2e_three_identical_runs_for_every_target() -> None:
    """Every target, 3 replays (rule fallback: deterministic, no model files needed)."""
    from telltale_evals.services import DOWN_URL, URL_ENV

    runs = e2e.run_replays(3, env_extra={URL_ENV: DOWN_URL})
    verdicts = compare_runs(runs)
    assert {v.target for v in verdicts} == {
        "sdlc-pipeline",
        "claude-code-bmad",
        "react-agent",
        "mini-swe-agent",
    }
    for v in verdicts:
        assert v.passed_runs == 3, (v.target, v.fired, v.expected)
        assert v.identical, (v.target, v.differences)
        assert v.findings > 0, v.target


@pytest.mark.slow
def test_M14_T05_B1_injection_sensor_disabled_fails_injection_scenarios() -> None:
    from telltale_evals.services import DOWN_URL, URL_ENV

    run, expecting, failed = e2e.weakened_injection(env_extra={URL_ENV: DOWN_URL})
    assert expecting, "some scenario must expect injection"
    assert failed == expecting
    assert not run.ok and run.exit_code == 1
    for t in run.card["targets"]:
        assert "prompt_injection" not in t["sensors_fired"]
