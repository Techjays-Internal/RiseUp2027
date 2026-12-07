"""M04-T02 — Engine run loop and findings grouping."""

from __future__ import annotations

from datetime import UTC, datetime

from telltale_core.manifest import default_profile, default_profile_for_event
from telltale_core.models import Evidence, Finding, Reading, Severity
from telltale_core.patterns import PLACEHOLDER_RE
from telltale_sensors.base import BaseSensor
from telltale_sensors.config import parse_config
from telltale_sensors.engine import Engine
from telltale_sensors.grouping import GroupedFinding, rank
from telltale_sensors.registry import Registry
from telltale_sensors.sinks import FindingSink, InMemoryFindingSink

KEY = "[SECRET:aws_access_key:3fa1b2c9]"


class FakeSecret(BaseSensor):
    """Emits one secret reading per placeholder in the input (stands in for secret_leak)."""

    name = "secret_leak"

    def read(self, ctx):
        text = ctx.payload.input_redacted if ctx.payload else ""
        return [
            Reading(
                label=f"secret.{m.group('type')}",
                severity=Severity.HIGH,
                confidence=0.99,
                evidence=Evidence(field="input", start=m.start(), end=m.end(), excerpt=m.group(0)),
            )
            for m in PLACEHOLDER_RE.finditer(text or "")
        ]


def _spy(name: str, calls: list[str]):
    class Spy(BaseSensor):
        def read(self, ctx):
            calls.append(self.name)
            return []

    Spy.name = name
    return Spy


def _engine(*sensors, sink=None) -> Engine:
    reg = Registry()
    for cls in sensors:
        reg.register(cls.name, cls)
    return Engine(registry=reg, config=parse_config({}), sink=sink)


def test_M04_T02_G1_shell_profile_runs_only_destructive_and_secret(factory, make_endpoint) -> None:
    calls: list[str] = []
    names = [
        "token_counter",
        "secret_leak",
        "destructive_command",
        "loop_detector",
        "prompt_injection",
        "test_tampering",
        "self_admitted_error",
    ]
    engine = _engine(*[_spy(n, calls) for n in names])
    ep = make_endpoint("shell", name="coder › shell", profile=default_profile("shell"))
    engine.process(factory.ctx("shell", input='{"command": "ls"}', endpoint=ep))
    assert sorted(calls) == ["destructive_command", "secret_leak"]


def test_M04_T02_G1_real_engine_shell_profile(factory, make_endpoint) -> None:
    engine = Engine(config=parse_config({}))
    ep = make_endpoint("shell", name="coder › shell", profile=default_profile("shell"))
    chosen = [s.name for s in engine.sensors_for(factory.ctx("shell", endpoint=ep))]
    assert sorted(chosen) == ["destructive_command", "secret_leak"]


def test_M04_T02_G2_same_secret_five_times_one_finding(factory, make_endpoint) -> None:
    sink = InMemoryFindingSink()
    engine = _engine(FakeSecret, sink=sink)
    ep = make_endpoint("llm", name="support-agent › llm", profile=["secret_leak"])
    for step in range(1, 6):
        engine.process(factory.ctx("llm_call", input=f"use {KEY}", endpoint=ep, step=step))
    found = engine.findings()
    assert len(found) == 1
    assert found[0].finding.occurrences == 5
    assert found[0].finding.step == 1
    assert len(sink.readings) == 5
    assert len(sink.findings()) == 1 and sink.findings()[0].occurrences == 5
    assert isinstance(sink, FindingSink)


def _gf(sev: str, conf: float, minute: int = 0, label: str = "x") -> GroupedFinding:
    at = datetime(2026, 12, 1, 9, minute, tzinfo=UTC)
    return GroupedFinding(
        Finding(
            finding_id=f"fd_{sev}{conf}{minute}",
            sensor="s",
            label=label,
            group_key=f"{sev}{conf}{minute}",
            session_id="s1",
            severity=sev,
            confidence=conf,
            created_at=at,
            updated_at=at,
        ),
        endpoint_name="a › b",
    )


def test_M04_T02_G3_ranking_severity_then_confidence() -> None:
    items = [_gf("medium", 0.99), _gf("high", 0.5), _gf("low", 1.0), _gf("high", 0.9)]
    ranked = [(g.finding.severity, g.finding.confidence) for g in rank(items)]
    assert ranked == [("high", 0.9), ("high", 0.5), ("medium", 0.99), ("low", 1.0)]


def test_M04_T02_G3_ranking_ties_broken_by_recency() -> None:
    older, newer = _gf("high", 0.9, minute=1), _gf("high", 0.9, minute=5)
    assert rank([older, newer])[0] is newer


def test_M04_T02_G3_engine_returns_ranked_findings(factory, make_endpoint) -> None:
    class Mixed(BaseSensor):
        name = "mixed"

        def read(self, ctx):
            return [
                Reading(label="m.medium", severity=Severity.MEDIUM, confidence=0.95),
                Reading(label="m.high_low_conf", severity=Severity.HIGH, confidence=0.6),
                Reading(label="m.high", severity=Severity.HIGH, confidence=0.9),
            ]

    engine = _engine(Mixed)
    engine.process(factory.ctx("tool_call", input="{}", endpoint=make_endpoint(profile=["mixed"])))
    assert [g.finding.label for g in engine.findings()] == ["m.high", "m.high_low_conf", "m.medium"]


def test_M04_T02_G4_text_has_endpoint_name_and_step(factory, make_endpoint) -> None:
    engine = _engine(FakeSecret)
    ep = make_endpoint("llm", name="support-agent › llm", profile=["secret_leak"])
    engine.process(factory.ctx("llm_call", input=f"key {KEY}", endpoint=ep, step=3))
    text = engine.findings()[0].finding.text
    assert text is not None
    assert "support-agent › llm" in text.where
    assert "step 3" in text.where
    assert "session s1" in text.where
    assert text.what == "Credential sent to a model"
    assert text.why and text.what_to_do


def test_M04_T02_G4_runtime_name_without_manifest(factory) -> None:
    engine = _engine(FakeSecret)
    ctx = factory.ctx(
        "llm_call", input=f"key {KEY}", step=7, attrs={"telltale.agent": "support-agent"}
    )
    engine.process(ctx)
    g = engine.findings()[0]
    assert g.endpoint_name == "support-agent › llm"
    assert g.finding.text.where == "support-agent › llm, session s1, step 7"


def test_M04_T02_B1_no_endpoint_uses_event_default(factory) -> None:
    calls: list[str] = []
    names = ["token_counter", "secret_leak", "destructive_command", "loop_detector"]
    engine = _engine(*[_spy(n, calls) for n in names])
    ctx = factory.ctx("tool_call", input="{}")
    assert engine.profile(ctx) == default_profile_for_event("tool_call")
    engine.process(ctx)
    assert sorted(calls) == ["loop_detector", "secret_leak"]
    calls.clear()
    # an endpoint with an empty profile also falls back
    engine.process(factory.ctx("llm_call", input="hi"))
    assert sorted(calls) == ["secret_leak", "token_counter"]


def test_M04_T02_B2_same_secret_two_sessions_two_findings(factory, make_endpoint) -> None:
    engine = _engine(FakeSecret)
    ep = make_endpoint("llm", name="support-agent › llm", profile=["secret_leak"])
    engine.process(factory.ctx("llm_call", input=KEY, endpoint=ep, session="a"))
    engine.process(factory.ctx("llm_call", input=KEY, endpoint=ep, session="b"))
    found = engine.findings()
    assert len(found) == 2
    assert {g.finding.session_id for g in found} == {"a", "b"}
    assert all(g.finding.occurrences == 1 for g in found)
    assert found[0].finding.group_key == found[1].finding.group_key
    assert found[0].finding.finding_id != found[1].finding.finding_id


def test_M04_T02_extra_different_secrets_are_different_findings(factory, make_endpoint) -> None:
    engine = _engine(FakeSecret)
    ep = make_endpoint("llm", profile=["secret_leak"])
    engine.process(factory.ctx("llm_call", input=KEY, endpoint=ep))
    engine.process(factory.ctx("llm_call", input="[SECRET:aws_access_key:0badc0de]", endpoint=ep))
    assert len(engine.findings()) == 2


def test_M04_T02_extra_readings_filled_by_engine(factory, make_endpoint) -> None:
    engine = _engine(FakeSecret)
    ep = make_endpoint("llm", profile=["secret_leak"])
    ctx = factory.ctx("llm_call", input=KEY, endpoint=ep)
    (r,) = engine.process(ctx)
    assert r.reading_id and r.reading_id.startswith("rd_")
    assert r.span_id == ctx.span.span_id
    assert r.session_id == "s1"
    assert r.endpoint_id == ep.endpoint_id
    assert r.sensor == "secret_leak" and r.sensor_version == "1.0.0"
    assert r.created_at == ctx.span.started_at


def test_M04_T02_extra_window_trimmed_to_config(factory, make_endpoint) -> None:
    seen: list[int] = []

    class Flow(BaseSensor):
        name = "flowy"
        kind = "flow"

        def read(self, ctx):
            seen.append(len(ctx.recent_spans))
            return []

    reg = Registry()
    reg.register("flowy", Flow)
    engine = Engine(registry=reg, config=parse_config({"engine": {"window": 5}}))
    ep = make_endpoint(profile=["flowy"])
    for _ in range(8):
        engine.process(factory.ctx("tool_call", input="{}", endpoint=ep))
    assert max(seen) == 5


def test_M04_T02_extra_run_order_point_before_flow(factory, make_endpoint) -> None:
    order: list[str] = []

    def mk(name: str, kind: str, engine_kind: str = "rule"):
        class S(BaseSensor):
            def read(self, ctx):
                order.append(self.name)
                return []

        S.name, S.kind, S.engine = name, kind, engine_kind
        return S

    engine = _engine(mk("decide", "point", "decision"), mk("flow1", "flow"), mk("point1", "point"))
    ep = make_endpoint(profile=["decide", "flow1", "point1"])
    engine.process(factory.ctx("tool_call", input="{}", endpoint=ep))
    assert order == ["point1", "decide", "flow1"]


def test_M04_T02_extra_process_never_raises(factory, make_endpoint) -> None:
    class BadSink:
        def write_readings(self, readings):
            raise OSError("disk full")

        def upsert_finding(self, grouped):
            raise OSError("disk full")

    engine = _engine(FakeSecret, sink=BadSink())
    ep = make_endpoint("llm", profile=["secret_leak"])
    assert engine.process(factory.ctx("llm_call", input=KEY, endpoint=ep)) == []


def test_M04_T02_extra_finding_ids_deterministic(factory, make_endpoint) -> None:
    ep = make_endpoint("llm", profile=["secret_leak"])
    ids = []
    for _ in range(2):
        engine = _engine(FakeSecret)
        engine.process(factory.ctx("llm_call", input=KEY, endpoint=ep, span_id="aa" * 8))
        ids.append(engine.findings()[0].finding.finding_id)
    assert ids[0] == ids[1]
