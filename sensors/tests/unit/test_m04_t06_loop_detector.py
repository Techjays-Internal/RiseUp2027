"""M04-T06 — Loop detector sensor."""

from __future__ import annotations

import json
from pathlib import Path

from telltale_core.manifest import Manifest
from telltale_sensors.compare import compare, expected_path_for
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine
from telltale_sensors.fixtures import run_fixture
from telltale_sensors.history import StaticHistory

FIXTURES = Path(__file__).resolve().parents[3] / "fixtures" / "otlp"
AGENT = {"telltale.agent": "coder"}


def _call(engine, factory, tool: str, args: dict, **kw):
    ctx = factory.ctx("tool_call", input=json.dumps(args), tool=tool, attrs=AGENT, **kw)
    return engine.process(ctx)


def _loop_findings(engine, label: str = "loop.repeat"):
    return [g for g in engine.findings() if g.finding.label == label]


def test_M04_T06_G1_loop_fixture_repeat_count_4() -> None:
    fixture = FIXTURES / "loop.json"
    _, found = run_fixture(fixture)
    result = compare([g.view() for g in found], expected_path_for(fixture))
    assert result.ok, result.diff
    (g,) = found
    assert g.finding.label == "loop.repeat"
    assert g.value == 4.0
    assert g.finding.severity == "medium"
    assert g.endpoint_name == "coder › run_tests"
    assert "run_tests" in g.finding.text.what and "4 times" in g.finding.text.what


def test_M04_T06_G2_steps_3_5x_median_flags_loop_steps(factory) -> None:
    history = StaticHistory({"coder": {"steps": [2, 2, 2, 2, 2]}})
    engine = Engine(config=parse_config({}), history=history)
    for i in range(7):  # 7 steps = 3.5x the median of 2
        _call(engine, factory, f"tool_{i}", {"i": i})
    (g,) = _loop_findings(engine, "loop.steps")
    assert g.value == 3.5
    assert g.finding.severity == "medium"
    assert _loop_findings(engine, "loop.repeat") == []


def test_M04_T06_G2_insufficient_baseline_no_loop_steps(factory) -> None:
    history = StaticHistory({"coder": {"steps": [2, 2, 2]}})  # only 3 prior sessions
    engine = Engine(config=parse_config({}), history=history)
    for i in range(20):
        _call(engine, factory, f"tool_{i}", {"i": i})
    assert _loop_findings(engine, "loop.steps") == []


def test_M04_T06_B1_same_tool_different_args_no_finding(factory) -> None:
    engine = Engine(config=parse_config({}))
    for i in range(6):
        _call(engine, factory, "run_tests", {"cmd": f"pytest tests/test_{i}.py"})
    assert engine.findings() == []


def test_M04_T06_B2_exempt_polling_tool_no_finding(factory) -> None:
    manifest = Manifest(version=1, repo="coder", polling_tools=["wait_for_job"])
    engine = Engine(config=parse_config({}), manifest=manifest)
    for _ in range(10):
        _call(engine, factory, "wait_for_job", {"job": 7})
    assert engine.findings() == []


def test_M04_T06_B2_exempt_via_config(factory) -> None:
    cfg = parse_config({"sensors": {"loop_detector": {"polling_tools": ["check_status"]}}})
    engine = Engine(config=cfg)
    for _ in range(10):
        _call(engine, factory, "check_status", {})
    assert engine.findings() == []


def test_M04_T06_B3_interleaved_repeats_no_loop_repeat(factory) -> None:
    engine = Engine(config=parse_config({}))
    for tool in ["A", "B", "A", "B", "A"]:
        _call(engine, factory, tool, {"x": 1})
    assert _loop_findings(engine) == []


def test_M04_T06_extra_model_calls_between_repeats_do_not_break_run(factory) -> None:
    engine = Engine(config=parse_config({}))
    for _ in range(3):
        engine.process(factory.ctx("llm_call", input="try again", attrs=AGENT))
        _call(engine, factory, "run_tests", {"cmd": "pytest -q"})
        engine.process(factory.ctx("tool_result", output="1 failed", tool="run_tests"))
    (g,) = _loop_findings(engine)
    assert g.value == 3.0


def test_M04_T06_extra_two_repeats_below_threshold(factory) -> None:
    engine = Engine(config=parse_config({}))
    _call(engine, factory, "run_tests", {"cmd": "pytest"})
    _call(engine, factory, "run_tests", {"cmd": "pytest"})
    _call(engine, factory, "edit", {"f": 1})
    _call(engine, factory, "run_tests", {"cmd": "pytest"})
    assert engine.findings() == []


def test_M04_T06_extra_json_key_order_does_not_matter(factory) -> None:
    engine = Engine(config=parse_config({}))
    for args in ['{"a": 1, "b": 2}', '{"b": 2, "a": 1}', '{"a":1,"b":2}']:
        engine.process(factory.ctx("tool_call", input=args, tool="t", attrs=AGENT))
    (g,) = _loop_findings(engine)
    assert g.value == 3.0


def test_M04_T06_extra_shell_repeats_detected(factory, make_endpoint) -> None:
    # core's default shell profile has no loop detector; an endpoint profile can add it
    ep = make_endpoint("shell", name="claude-code › Bash", profile=["loop_detector"])
    engine = Engine(config=parse_config({}))
    for _ in range(4):
        engine.process(
            factory.ctx(
                "shell", input=json.dumps({"command": "pytest -q"}), tool="Bash", endpoint=ep
            )
        )
    (g,) = _loop_findings(engine)
    assert g.value == 4.0 and g.finding.occurrences == 2
