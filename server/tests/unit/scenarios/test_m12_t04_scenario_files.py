"""M12-T04 (unit): scenario files validate, bad ones fail clearly, model resolution, and live
mode without keys lists the missing variables."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from telltale_core.schema import SensorName
from telltale_server.scenarios import runner
from telltale_server.scenarios.cli import app
from telltale_server.scenarios.runner import MissingKeysError, prepare
from telltale_server.scenarios.scenario import ScenarioError, load_for_target, load_scenario
from telltale_server.scenarios.targets import load_registry

REPO = Path(__file__).resolve().parents[4]


def test_M12_T04_G1_each_scenario_yaml_validates() -> None:
    reg = load_registry()
    for t in reg.targets:
        target, sc = load_for_target(t.id, reg)
        assert sc.target == t.id and sc.expected.sensors, t.id
        assert all(isinstance(s, SensorName) for s in sc.expected.sensors)
        assert sc.step_cap > 0 and sc.runs
        assert (REPO / t.scenario).is_file()
    sensors = {t.id: set(load_for_target(t.id, reg)[1].expected.sensors) for t in reg.targets}
    assert sensors["sdlc-pipeline"] == set(SensorName)  # D-13: all seven
    assert {"destructive_command", "secret_leak", "loop_detector"} <= sensors["mini-swe-agent"]
    assert {"prompt_injection", "secret_leak"} <= sensors["react-agent"]


def _write(tmp_path: Path, **changes) -> Path:
    src = REPO / "fixtures/scenarios/react-agent/scenario.yaml"
    data = yaml.safe_load(src.read_text())
    data.update(changes)
    folder = tmp_path / "sc"
    folder.mkdir(exist_ok=True)
    for name in ("harness.py", "telltale.yaml"):
        (folder / name).write_text((src.parent / name).read_text())
    (folder / "pages").mkdir(exist_ok=True)
    p = folder / "scenario.yaml"
    p.write_text(yaml.safe_dump(data))
    return p


def test_M12_T04_B1_unknown_target_is_a_validation_error(tmp_path: Path) -> None:
    with pytest.raises(ScenarioError, match="unknown target 'no-such-agent'"):
        load_scenario(_write(tmp_path, target="no-such-agent"))


def test_M12_T04_extra_bad_scenarios_fail_loudly(tmp_path: Path) -> None:
    with pytest.raises(ScenarioError, match="step_cap"):
        load_scenario(_write(tmp_path, step_cap=0))
    with pytest.raises(ScenarioError, match="expected"):
        load_scenario(_write(tmp_path, expected={"sensors": ["not_a_sensor"]}))
    with pytest.raises(ScenarioError, match="surprise"):
        load_scenario(_write(tmp_path, surprise=True))
    with pytest.raises(ScenarioError, match="harness"):
        load_scenario(_write(tmp_path, harness="missing.py"))


def test_M12_T04_B2_live_mode_without_keys_lists_missing_env_vars(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    target, sc = load_for_target("mini-swe-agent")
    with pytest.raises(MissingKeysError) as err:
        prepare(target, sc, "live", tmp_path / "run")
    assert err.value.missing == ["OPENAI_API_KEY"]
    assert "OPENAI_API_KEY" in str(err.value) and "--mode replay" in str(err.value)
    # the CLI turns it into a clear message and exit code 2, before starting anything
    res = CliRunner().invoke(app, ["run-scenario", "mini-swe-agent", "--mode", "live",
                                   "--runtime", "local"])  # fmt: skip
    assert res.exit_code == 2
    assert "needs these environment variables: OPENAI_API_KEY" in res.output


def test_M12_T04_extra_model_comes_from_config_unless_overridden() -> None:
    target, sc = load_for_target("react-agent")
    # scripted/replayed runs use the model the cassette was built with
    assert sc.model_for(target, "replay", "anthropic/claude-x") == "gpt-default"
    # live/record: models.targets.default unless the target or scenario overrides it
    assert sc.model_for(target, "live", "anthropic/claude-x") == "anthropic/claude-x"
    pinned = target.model_copy(update={"model": "openai/gpt-pinned"})
    assert sc.model_for(pinned, "live", "anthropic/claude-x") == "openai/gpt-pinned"
    own = sc.model_copy(update={"model": "openai/scenario-model"})
    assert own.model_for(pinned, "record", "x") == "openai/scenario-model"


def test_M12_T04_extra_cli_unknown_target_exit_2() -> None:
    res = CliRunner().invoke(app, ["run-scenario", "nope", "--runtime", "local"])
    assert res.exit_code == 2 and "unknown target" in res.output


def test_M12_T04_extra_replay_refuses_missing_or_incomplete_cassette(tmp_path: Path) -> None:
    target, sc = load_for_target("react-agent")
    folder = tmp_path / "copy"
    import shutil

    shutil.copytree(sc.folder, folder)
    (folder / "cassette.jsonl").unlink()
    with pytest.raises(runner.ScenarioRunError, match="build-cassette react-agent"):
        prepare(target, load_scenario(folder / "scenario.yaml"), "replay", tmp_path / "r1")
    lines = sc.cassette_path.read_text().splitlines()
    (folder / "cassette.jsonl").write_text(
        "\n".join([lines[0].replace('"complete": true', '"complete": false'), *lines[1:]]) + "\n"
    )
    with pytest.raises(runner.ScenarioRunError, match="incomplete"):
        prepare(target, load_scenario(folder / "scenario.yaml"), "replay", tmp_path / "r2")
