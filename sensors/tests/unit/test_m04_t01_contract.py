"""M04-T01 — Sensor contract, registry, config."""

from __future__ import annotations

import importlib
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from telltale_core.models import Reading, Severity
from telltale_sensors.base import BaseSensor, Sensor
from telltale_sensors.config import (
    DEFAULT_CONFIG_PATH,
    SensorConfigError,
    TokenCounterSettings,
    load_sensor_config,
    parse_config,
)
from telltale_sensors.engine import SENSOR_ERROR, Engine
from telltale_sensors.registry import Registry

BUILTINS = {"token_counter", "secret_leak", "destructive_command", "loop_detector"}


class _Ok(BaseSensor):
    name = "ok_sensor"

    def read(self, ctx):
        return [Reading(label="ok.hit", severity=Severity.LOW, confidence=0.9)]


class _Boom(BaseSensor):
    name = "boom_sensor"

    def read(self, ctx):
        raise RuntimeError("sensor exploded")


def _engine(*sensors, config=None) -> Engine:
    reg = Registry()
    for cls in sensors:
        reg.register(cls.name, cls)
    return Engine(registry=reg, config=config or parse_config({}))


def test_M04_T01_G1_registry_discovers_builtin_sensors() -> None:
    reg = Registry.discover()
    assert set(reg.names()) >= BUILTINS
    assert not (BUILTINS & set(reg.load_errors))


def test_M04_T01_G1_builtins_follow_the_contract() -> None:
    engine = Engine(config=parse_config({}))
    for name in BUILTINS:
        sensor = engine.sensors[name]
        assert isinstance(sensor, Sensor)
        assert sensor.name == name
        assert sensor.version
        assert sensor.engine in {"rule", "flow", "decision", "rule+decision"}
        assert sensor.kind in {"point", "flow", "correlation"}


def test_M04_T01_G2_entry_point_sensor_discovered_without_code_change(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, factory, make_endpoint
) -> None:
    (tmp_path / "tt_plugin_sensor.py").write_text(
        textwrap.dedent(
            """
            from telltale_core.models import Reading, Severity
            from telltale_sensors.base import BaseSensor

            class PluginSensor(BaseSensor):
                name = "plugin_sensor"
                def read(self, ctx):
                    return [Reading(label="plugin.hit", severity=Severity.MEDIUM, confidence=0.8)]
            """
        )
    )
    dist = tmp_path / "tt_plugin_sensor-0.1.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text(
        "Metadata-Version: 2.1\nName: tt-plugin-sensor\nVersion: 0.1.0\n"
    )
    (dist / "entry_points.txt").write_text(
        "[telltale.sensors]\nplugin_sensor = tt_plugin_sensor:PluginSensor\n"
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    importlib.invalidate_caches()
    try:
        reg = Registry.discover()
        assert "plugin_sensor" in reg.names()
        assert set(reg.names()) >= BUILTINS
        engine = Engine(registry=reg, config=parse_config({}))
        ep = make_endpoint(profile=["plugin_sensor"])
        readings = engine.process(factory.ctx("tool_call", input="{}", endpoint=ep))
        assert [r.label for r in readings] == ["plugin.hit"]
        assert readings[0].sensor == "plugin_sensor"
        assert len(engine.findings()) == 1
    finally:
        sys.modules.pop("tt_plugin_sensor", None)


def test_M04_T01_B1_raising_sensor_isolated(factory, make_endpoint, caplog) -> None:
    engine = _engine(_Boom, _Ok)
    ep = make_endpoint(profile=["boom_sensor", "ok_sensor"])
    readings = engine.process(factory.ctx("tool_call", input="{}", endpoint=ep))
    by_sensor = {r.sensor: r for r in readings}
    assert by_sensor["boom_sensor"].label == SENSOR_ERROR
    assert by_sensor["boom_sensor"].severity == Severity.INFO
    assert "RuntimeError" in by_sensor["boom_sensor"].evidence.excerpt
    assert by_sensor["ok_sensor"].label == "ok.hit"
    # the error reading never becomes a finding; the ok reading does
    assert [g.finding.label for g in engine.findings()] == ["ok.hit"]


def test_M04_T01_B2_slow_sensor_times_out(factory, make_endpoint) -> None:
    release = threading.Event()

    class Slow(BaseSensor):
        name = "slow_sensor"

        def read(self, ctx):
            release.wait(10)
            return [Reading(label="slow.late", severity=Severity.HIGH, confidence=1.0)]

    config = parse_config({"engine": {"sensor_timeout_s": 0.2}})
    engine = _engine(Slow, _Ok, config=config)
    ep = make_endpoint(profile=["slow_sensor", "ok_sensor"])
    try:
        t0 = time.monotonic()
        readings = engine.process(factory.ctx("tool_call", input="{}", endpoint=ep))
        elapsed = time.monotonic() - t0
        assert elapsed < 2.0
        by_sensor = {r.sensor: r for r in readings}
        assert by_sensor["slow_sensor"].label == SENSOR_ERROR
        assert "timeout" in by_sensor["slow_sensor"].evidence.excerpt
        assert by_sensor["ok_sensor"].label == "ok.hit"
        # engine keeps working on the next span
        more = engine.process(
            factory.ctx("tool_call", input="{}", endpoint=make_endpoint(profile=["ok_sensor"]))
        )
        assert [r.label for r in more] == ["ok.hit"]
    finally:
        release.set()
        engine.close()


def test_M04_T01_B2_per_sensor_timeout_override(factory, make_endpoint) -> None:
    release = threading.Event()

    class Slow(BaseSensor):
        name = "slow_sensor"

        def read(self, ctx):
            release.wait(10)
            return []

    config = parse_config(
        {"engine": {"sensor_timeout_s": 30}, "sensors": {"slow_sensor": {"timeout_s": 0.1}}}
    )
    engine = _engine(Slow, config=config)
    try:
        t0 = time.monotonic()
        readings = engine.process(
            factory.ctx("tool_call", input="{}", endpoint=make_endpoint(profile=["slow_sensor"]))
        )
        assert time.monotonic() - t0 < 2.0
        assert readings[0].label == SENSOR_ERROR
    finally:
        release.set()
        engine.close()


def test_M04_T01_B3_negative_threshold_rejected() -> None:
    with pytest.raises(SensorConfigError) as exc:
        parse_config({"sensors": {"token_counter": {"spike_factor": -1}}})
    msg = str(exc.value)
    assert "sensors.token_counter.spike_factor" in msg
    assert "-1" in msg


def test_M04_T01_B3_negative_threshold_in_file(tmp_path: Path) -> None:
    p = tmp_path / "config.yaml"
    p.write_text("sensors:\n  loop_detector:\n    steps_factor: -2.5\n")
    with pytest.raises(SensorConfigError) as exc:
        load_sensor_config(p)
    assert "sensors.loop_detector.steps_factor" in str(exc.value)
    assert str(p) in str(exc.value)


def test_M04_T01_extra_shipped_config_loads_with_documented_defaults() -> None:
    assert DEFAULT_CONFIG_PATH.is_file()
    cfg = load_sensor_config(DEFAULT_CONFIG_PATH)
    tc = cfg.sensor("token_counter")
    assert isinstance(tc, TokenCounterSettings)
    assert tc.spike_factor == 3.0 and tc.min_prior_sessions == 5
    assert cfg.sensor("loop_detector").repeat_threshold == 3
    assert cfg.sensor("secret_leak").entropy.threshold == 4.5
    assert cfg.engine.window == 50
    # defaults in code match the shipped file
    assert parse_config({}).model_dump() == cfg.model_dump()


def test_M04_T01_extra_unknown_key_in_builtin_section_fails() -> None:
    with pytest.raises(SensorConfigError, match="spike_factr"):
        parse_config({"sensors": {"token_counter": {"spike_factr": 3}}})


def test_M04_T01_extra_plugin_section_kept_for_plugin(tmp_path: Path) -> None:
    from pydantic import BaseModel, Field

    class PluginSettings(BaseModel):
        enabled: bool = True
        timeout_s: float | None = None
        threshold: float = Field(gt=0)

    cfg = parse_config({"sensors": {"prompt_injection": {"threshold": 0.7}}})
    assert cfg.settings_for("prompt_injection", PluginSettings).threshold == 0.7
    bad = parse_config({"sensors": {"prompt_injection": {"threshold": -1}}})
    with pytest.raises(SensorConfigError, match="sensors.prompt_injection.threshold"):
        bad.settings_for("prompt_injection", PluginSettings)


def test_M04_T01_extra_disabled_sensor_not_run(factory, make_endpoint) -> None:
    config = parse_config({"sensors": {"ok_sensor": {"enabled": False}}})
    engine = _engine(_Ok, config=config)
    readings = engine.process(
        factory.ctx("tool_call", input="{}", endpoint=make_endpoint(profile=["ok_sensor"]))
    )
    assert readings == []


def test_M04_T01_extra_env_config_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    p = tmp_path / "c.yaml"
    p.write_text("sensors:\n  token_counter:\n    spike_factor: 5\n")
    monkeypatch.setenv("TELLTALE_SENSORS_CONFIG", str(p))
    assert load_sensor_config().sensor("token_counter").spike_factor == 5


def test_M04_T01_extra_bad_return_type_is_error_reading(factory, make_endpoint) -> None:
    class Bad(BaseSensor):
        name = "bad_sensor"

        def read(self, ctx):
            return "nope"

    engine = _engine(Bad)
    readings = engine.process(
        factory.ctx("tool_call", input="{}", endpoint=make_endpoint(profile=["bad_sensor"]))
    )
    assert readings[0].label == SENSOR_ERROR
