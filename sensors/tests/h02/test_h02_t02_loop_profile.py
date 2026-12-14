"""H02-T02 — loop_detector on shell and file-read spans (follow-up L2, additive core change)."""

from __future__ import annotations

from telltale_core.manifest import default_profile, flow_sensors_for_event
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine


def _run(factory, event: str, inp: str, n: int, cfg: dict | None = None) -> list[str]:
    engine = Engine(config=parse_config(cfg or {}))
    labels: list[str] = []
    try:
        for _ in range(n):
            ctx = factory.ctx(event, tool="Bash" if event == "shell" else "Read", input=inp)
            labels += [r.label for r in engine.process(ctx) if r.sensor == "loop_detector"]
    finally:
        engine.close()
    return labels


def test_H02_T02_L2_core_flow_sensors_are_additive() -> None:
    assert flow_sensors_for_event("shell") == ["loop_detector"]
    assert flow_sensors_for_event("file_read") == ["loop_detector"]
    assert flow_sensors_for_event("llm_call") == []
    # the LLD profile tables are unchanged (M00-T03-G3)
    assert default_profile("shell") == ["destructive_command", "secret_leak"]


def test_H02_T02_L2_three_identical_shell_commands_raise_a_loop(factory) -> None:
    assert "loop.repeat" in _run(factory, "shell", '{"command": "pytest tests/test_a.py"}', 3)


def test_H02_T02_L2_three_identical_file_reads_raise_a_loop(factory) -> None:
    assert "loop.repeat" in _run(factory, "file_read", '{"file_path": "src/app.py"}', 3)


def test_H02_T02_L2_two_shell_repeats_do_not(factory) -> None:
    assert _run(factory, "shell", '{"command": "pytest"}', 2) == []


def test_H02_T02_L2_switch_off_restores_the_old_profile(factory) -> None:
    off = {"engine": {"flow_on_actions": False}}
    assert _run(factory, "shell", '{"command": "pytest"}', 4, off) == []


def test_H02_T02_L2_endpoint_profile_stays_authoritative(factory, make_endpoint) -> None:
    engine = Engine(config=parse_config({}))
    ep = make_endpoint("shell", name="coder › shell", profile=default_profile("shell"))
    chosen = [s.name for s in engine.sensors_for(factory.ctx("shell", endpoint=ep))]
    engine.close()
    assert sorted(chosen) == ["destructive_command", "secret_leak"]
