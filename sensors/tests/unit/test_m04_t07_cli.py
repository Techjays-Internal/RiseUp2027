"""M04-T07 — Engine CLI for fixtures."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from telltale_sensors.cli import app

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "otlp"
DETERMINISTIC = [
    "secret_leak.json",
    "destructive.json",
    "loop.json",
    "clean_session.json",
    "claude_code_hooks.json",
]
runner = CliRunner()


@pytest.mark.parametrize("name", DETERMINISTIC)
def test_M04_T07_G1_every_deterministic_fixture_passes_compare(name: str) -> None:
    result = runner.invoke(app, ["run", "--fixture", str(FIXTURES / name), "--compare"])
    assert result.exit_code == 0, result.output
    assert "match" in result.output
    assert "MISMATCH" not in result.output


def test_M04_T07_G1_demo_lines(tmp_path: Path) -> None:
    args = ["run", "--brief", "--compare"]
    for name in DETERMINISTIC[:4]:
        args += ["-f", str(FIXTURES / name)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert lines[0] == (
        "fixture secret_leak.json ... 1 finding  HIGH  secret.aws_access_key  "
        '"support-agent › llm" step 3  ×2'
    )
    assert lines[1] == (
        "fixture destructive.json ... 1 finding  HIGH  destructive.rm_rf_outside_workspace  "
        '"coder › shell" step 7'
    )
    assert lines[2].startswith("fixture loop.json .......... 1 finding  MED   loop.repeat")
    assert "(run_tests ×4)" in lines[2]
    assert lines[3] == "fixture clean_session.json . 0 findings"
    assert lines[4] == "compare with expected ...... 4/4 match"


MODEL_SENSORS = ("prompt_injection", "test_tampering", "self_admitted_error")


def test_M04_T07_extra_every_fixture_passes_with_model_sensors_skipped(monkeypatch) -> None:
    """Without the M06 model sensors installed, their expected findings are skipped."""
    from telltale_sensors.registry import Registry

    discover = Registry.discover.__func__

    def without_model_sensors(cls, *args, **kwargs):
        reg = discover(cls, *args, **kwargs)
        for name in MODEL_SENSORS:
            reg.unregister(name)
        return reg

    monkeypatch.setattr(Registry, "discover", classmethod(without_model_sensors))
    args = ["run", "--brief", "--compare"]
    for path in sorted(FIXTURES.glob("*.json")):
        args += ["-f", str(path)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "skipped, sensor not installed" in result.output


def test_M04_T07_extra_every_fixture_passes_with_model_sensors_installed(monkeypatch) -> None:
    """With M06 installed its findings are real (rule fallback here: service unreachable)."""
    from telltale_sensors.registry import Registry

    if not all(name in Registry.discover() for name in MODEL_SENSORS):
        pytest.skip("M06 model sensors not installed")
    monkeypatch.setenv("TELLTALE__MODELS__DECISION__URL", "http://127.0.0.1:9")
    args = ["run", "--brief", "--compare", "--allow-fallback"]
    args += ["--manifest", str(FIXTURES / "manifest.yaml")]
    for path in sorted(FIXTURES.glob("*.json")):
        args += ["-f", str(path)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "skipped, sensor not installed" not in result.output
    assert "injection" in result.output and "admission.genuine" in result.output


def _tampered(tmp_path: Path, name: str, old: str, new: str) -> Path:
    src = FIXTURES / name
    dst = tmp_path / name
    shutil.copy(src, dst)
    expected = src.with_name(name.removesuffix(".json") + ".expected.yaml")
    text = expected.read_text(encoding="utf-8")
    assert old in text
    (tmp_path / expected.name).write_text(text.replace(old, new), encoding="utf-8")
    return dst


def test_M04_T07_B1_tampered_expected_fails_with_diff(tmp_path: Path) -> None:
    fixture = _tampered(tmp_path, "secret_leak.json", "severity: high", "severity: medium")
    result = runner.invoke(app, ["run", "--fixture", str(fixture), "--compare"])
    assert result.exit_code == 1, result.output
    assert "MISMATCH" in result.output
    assert "--- expected" in result.output and "+++ actual" in result.output
    assert "-  severity: medium" in result.output or "-    severity: medium" in result.output
    assert "+  severity: high" in result.output or "+    severity: high" in result.output


def test_M04_T07_B1_expected_no_findings_but_one_found(tmp_path: Path) -> None:
    src = FIXTURES / "loop.json"
    shutil.copy(src, tmp_path / "loop.json")
    (tmp_path / "loop.expected.yaml").write_text("fixture: loop.json\nfindings: []\n")
    result = runner.invoke(app, ["run", "-f", str(tmp_path / "loop.json"), "--compare"])
    assert result.exit_code == 1
    assert "loop.repeat" in result.output


def test_M04_T07_B1_count_mismatch_fails(tmp_path: Path) -> None:
    fixture = _tampered(tmp_path, "destructive.json", "spans: 4", "spans: 5")
    result = runner.invoke(app, ["run", "-f", str(fixture), "--compare"])
    assert result.exit_code == 1
    assert "counts.spans: expected 5, actual 4" in result.output


def test_M04_T07_extra_json_output() -> None:
    result = runner.invoke(app, ["run", "-f", str(FIXTURES / "loop.json"), "--json"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    (finding,) = data["findings"]
    assert finding["label"] == "loop.repeat" and finding["value"] == 4.0
    assert finding["endpoint_name"] == "coder › run_tests"


def test_M04_T07_extra_missing_fixture_exit_2(tmp_path: Path) -> None:
    result = runner.invoke(app, ["run", "-f", str(tmp_path / "nope.json")])
    assert result.exit_code == 2


def test_M04_T07_extra_bad_config_exit_2(tmp_path: Path) -> None:
    cfg = tmp_path / "c.yaml"
    cfg.write_text("sensors:\n  token_counter:\n    spike_factor: -3\n")
    result = runner.invoke(app, ["run", "-f", str(FIXTURES / "loop.json"), "--config", str(cfg)])
    assert result.exit_code == 2
    assert "spike_factor" in result.output


def test_M04_T07_extra_manifest_names_used(tmp_path: Path) -> None:
    manifest = tmp_path / "telltale.yaml"
    manifest.write_text(
        "version: 1\nrepo: coder\nendpoints:\n"
        "  - id: ep_860083\n    name: coder › test runner\n    position: outlet\n    kind: tool\n"
        "    sensors: [loop_detector]\n"
    )
    result = runner.invoke(
        app, ["run", "-f", str(FIXTURES / "loop.json"), "--manifest", str(manifest), "--brief"]
    )
    assert result.exit_code == 0, result.output
    assert '"coder › test runner"' in result.output


def test_M04_T07_extra_list_command() -> None:
    result = runner.invoke(app, ["list"])
    assert result.exit_code == 0
    for name in ("token_counter", "secret_leak", "destructive_command", "loop_detector"):
        assert name in result.output


def test_M04_T07_extra_registered_in_telltale_cli() -> None:
    from importlib.metadata import entry_points

    eps = {ep.name: ep.value for ep in entry_points(group="telltale.cli")}
    assert eps.get("sensors") == "telltale_sensors.cli:app"
