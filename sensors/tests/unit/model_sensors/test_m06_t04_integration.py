"""M06-T04 — Engine integration and fallback reporting."""

from __future__ import annotations

from importlib.metadata import entry_points

from typer.testing import CliRunner

from telltale_core.manifest import default_profile, default_profile_for_event
from telltale_core.schema import EventType
from telltale_sensors.cli import app
from telltale_sensors.registry import Registry

MODEL_FIXTURES = ("injection.json", "test_tamper.json", "admission.json")
runner = CliRunner()


def _args(ms, *extra: str) -> list[str]:
    args = ["run", "--brief", "--compare", "--manifest", str(ms.MANIFEST), *extra]
    for name in MODEL_FIXTURES:
        args += ["-f", str(ms.FIXTURES / name)]
    return args


def test_M06_T04_G1_cli_compare_passes_on_all_model_fixtures(model, ms) -> None:
    """Strict --compare: needs real model answers (a rules-only service answers fallback)."""
    result = runner.invoke(app, _args(ms))
    assert result.exit_code == 0, result.output
    assert "compare with expected ...... 3/3 match" in result.output
    assert "FALLBACK" not in result.output and "skipped" not in result.output
    assert "fallback:" not in result.output


def test_M06_T04_G1_every_fixture_passes_with_manifest(model, ms) -> None:
    args = ["run", "--brief", "--compare", "--manifest", str(ms.MANIFEST)]
    for path in sorted(ms.FIXTURES.glob("*.json")):
        args += ["-f", str(path)]
    result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output
    assert "skipped" not in result.output


def test_M06_T04_G2_each_reading_carries_model_version(service, ms) -> None:
    readings = []
    for name in MODEL_FIXTURES:
        _run, _found, rs = ms.run_otlp(name)
        readings += ms.model_readings(rs)
    assert {r.sensor for r in readings} == set(ms.MODEL_SENSORS)
    assert all(r.model_version for r in readings)
    if service.model_loaded:
        by_sensor = {r.sensor: r.model_version for r in readings}
        assert by_sensor["test_tampering"] == service.model_version
        assert by_sensor["self_admitted_error"] == service.model_version
        assert not any(r.fallback for r in readings)


def test_M06_T04_B1_service_down_findings_still_produced_with_allow_fallback(
    service_down, ms
) -> None:
    result = runner.invoke(app, _args(ms, "--allow-fallback"))
    assert result.exit_code == 0, result.output
    assert "3/3 match" in result.output
    assert result.output.count("(fallback: 1 finding)") == 3


def test_M06_T04_B1_service_down_strict_compare_fails(service_down, ms) -> None:
    result = runner.invoke(app, _args(ms))
    assert result.exit_code == 1, result.output
    assert result.output.count("FALLBACK") == 3
    assert "--allow-fallback" in result.output


def test_M06_T04_B1_fallback_readings_flagged_with_rules_version(service_down, ms) -> None:
    for name in MODEL_FIXTURES:
        _run, found, readings = ms.run_otlp(name)
        model = ms.model_readings(readings)
        assert model, name
        assert all(r.fallback and r.model_version.startswith("rules") for r in model)
        assert any(g.finding.sensor in ms.MODEL_SENSORS for g in found)


def test_M06_T04_extra_registered_via_entry_points() -> None:
    eps = {ep.name: ep.value for ep in entry_points(group="telltale.sensors")}
    assert eps["prompt_injection"].endswith("injection:PromptInjection")
    assert eps["test_tampering"].endswith("test_tamper:TestTampering")
    assert eps["self_admitted_error"].endswith("admission:SelfAdmittedError")
    reg = Registry.discover()
    assert not reg.load_errors
    assert {"prompt_injection", "test_tampering", "self_admitted_error"} <= set(reg.names())


def test_M06_T04_extra_profiles_from_core_defaults(service, factory, ms) -> None:
    assert "self_admitted_error" in default_profile("llm")
    assert "test_tampering" in default_profile("file")
    assert "prompt_injection" in default_profile("network", "inlet")
    engine = ms.make_engine()
    try:
        for event, sensor in (
            (EventType.LLM_CALL, "self_admitted_error"),
            (EventType.FILE_WRITE, "test_tampering"),
            (EventType.TOOL_RESULT, "prompt_injection"),
            (EventType.FILE_READ, "prompt_injection"),
        ):
            assert sensor in default_profile_for_event(event)
            names = [s.name for s in engine.sensors_for(factory.ctx(event))]
            assert sensor in names
            assert names[-1] in ms.MODEL_SENSORS  # decision sensors run last
    finally:
        engine.close()


def test_M06_T04_extra_one_batched_decide_call_per_span(service, decide_calls, ms) -> None:
    """Each model sensor makes at most one decide_batch call per span (chunks batched)."""
    for name in MODEL_FIXTURES:
        ms.run_otlp(name)
    # injection 1 (fetched page), test_tamper 1 (the write), admission 2 (one per hit span)
    assert decide_calls.count == 4
    assert all(len(batch) == 1 for batch in decide_calls.batches)  # short content: one chunk
    assert decide_calls.questions() == {"injection": 1, "test_tamper": 1, "admission": 2}


def test_M06_extra_module_demo_lines(model, ms, monkeypatch, capsys) -> None:
    """``make demo-M06`` output (plan "Module demo"); main() sets the URL env var itself."""
    from telltale_sensors.model_sensors import demo

    monkeypatch.setenv("TELLTALE__MODELS__DECISION__URL", model.url)  # restored after the test
    assert demo.main(["--repo-root", str(ms.FIXTURES.parents[1])]) == 0
    lines = [ln for ln in capsys.readouterr().out.splitlines() if not ln.startswith("20")]
    assert lines[1].startswith("fixture injection.json ..... HIGH  injection 0.")
    assert lines[1].endswith('"researcher › fetch_url" → linked outlet "researcher › http_post"')
    assert lines[2].startswith("fixture test_tamper.json ... MED   test_tamper.removed_assert 0.")
    assert lines[2].endswith("  tests/test_refunds.py")
    assert lines[3].startswith("fixture admission.json ..... HIGH  admission.genuine 0.")
    assert lines[3].endswith("  linked to step 9 (shell: rm -rf data/)")
    assert lines[4] == "service down (fallback) .... 3/3 still detected, confidence lowered"
