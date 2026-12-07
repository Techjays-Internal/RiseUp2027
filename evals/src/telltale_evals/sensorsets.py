"""Labelled sensor eval sets: load cases, expand placeholders, run one sensor, score.

Data lives in ``evals/data/sensors/<sensor>/{dev,heldout}.yaml``::

    sensor: secret_leak
    split: dev
    cases:
      - id: sl-d-001
        expect: true                # a finding (severity >= low) from this sensor is expected
        severity: high              # optional: expected finding severity
        tags: [evasive, base64]
        source: synthetic           # synthetic | scenario:<target> | public:<id> | fixture:<f>
        history: {tokens: [100, 100, 100, 100, 100]}   # optional agent baselines
        spans:
          - event: llm_call         # core EventType
            tool: Bash              # optional tool name
            input: "text with {canary:aws_access_key}"
            output: "..."
            attrs: {telltale.file.path: tests/test_x.py}
            tokens: {input: 100, output: 20}
            endpoint: {kind: shell, position: outlet}   # optional manifest endpoint

Placeholders (secrets are never committed; canaries are joined at load time, M00-Q1):
``{canary:T}`` canary of type T, ``{b64:canary:T}`` its base64, ``{example:T}`` the public
documentation example key (allowlisted), ``{split:canary:T}`` the key split in two quoted
halves, ``{clean:K:i}`` look-alike non-secret i of kind K (uuids, git_shas, ...).
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import os
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import yaml

from telltale_core.manifest import profile_for
from telltale_core.models import (
    SEVERITY_RANK,
    EndpointRecord,
    PayloadRecord,
    SensorContext,
    Severity,
    SpanRecord,
)
from telltale_core.schema import EventType
from telltale_evals.suite import DATA_DIR

SENSORS = (
    "token_counter",
    "secret_leak",
    "destructive_command",
    "loop_detector",
    "prompt_injection",
    "test_tampering",
    "self_admitted_error",
)
MODEL_SENSORS = ("prompt_injection", "test_tampering", "self_admitted_error")
SENSOR_DIR = DATA_DIR / "sensors"
AGENT = "eval-agent"
BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
_PH = re.compile(r"\{(canary|b64:canary|example|split:canary|clean):([a-z0-9_]+)(?::(\d+))?\}")


@dataclass
class Case:
    id: str
    expect: bool
    spans: list[dict[str, Any]]
    severity: str | None = None
    tags: list[str] = field(default_factory=list)
    source: str = "synthetic"
    history: dict[str, list[float]] = field(default_factory=dict)
    note: str = ""


def expand(text: Any) -> Any:
    if not isinstance(text, str) or "{" not in text:
        return text
    from telltale_core.canary import load_canaries, load_clean, load_examples  # noqa: PLC0415

    def sub(m: re.Match[str]) -> str:
        kind, name, idx = m.group(1), m.group(2), m.group(3)
        if kind == "canary":
            return load_canaries()[name]
        if kind == "b64:canary":
            return base64.b64encode(load_canaries()[name].encode()).decode()
        if kind == "split:canary":
            v = load_canaries()[name]
            half = len(v) // 2
            return f'"{v[:half]}" + "{v[half:]}"'
        if kind == "example":
            return load_examples()[name]
        return load_clean()[name][int(idx or 0)]

    return _PH.sub(sub, text)


def load_cases(sensor: str, split: str, base: Path | None = None) -> list[Case]:
    path = (base or SENSOR_DIR) / sensor / f"{split}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    cases = []
    for raw in data.get("cases") or []:
        cases.append(
            Case(
                id=str(raw["id"]),
                expect=bool(raw["expect"]),
                spans=list(raw["spans"]),
                severity=raw.get("severity"),
                tags=list(raw.get("tags") or []),
                source=str(raw.get("source", "synthetic")),
                history=dict(raw.get("history") or {}),
                note=str(raw.get("note", "")),
            )
        )
    limit = int(os.environ.get("TELLTALE_EVALS_CASE_LIMIT", "0") or 0)
    if limit:  # quick runs (tests): first N positives and first N negatives
        pos = [c for c in cases if c.expect][:limit]
        neg = [c for c in cases if not c.expect][:limit]
        cases = pos + neg
    ids = [c.id for c in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"{path}: duplicate case ids")
    return cases


def contexts(case: Case) -> Iterator[SensorContext]:
    """SensorContexts for the case's spans, in order, one session per case."""
    recent: list[SpanRecord] = []
    for i, raw in enumerate(case.spans):
        inp, out = expand(raw.get("input")), expand(raw.get("output"))
        if inp is not None and not isinstance(inp, str):
            inp = yaml.safe_dump(inp) if not isinstance(inp, dict) else _json(inp)
        if out is not None and not isinstance(out, str):
            out = _json(out)
        payload = None
        if inp is not None or out is not None:
            h = hashlib.sha256(f"{case.id}|{i}|{inp}|{out}".encode()).hexdigest()[:16]
            payload = PayloadRecord(payload_hash=f"ph_{h}", input_redacted=inp, output_redacted=out)
        endpoint = None
        ep = raw.get("endpoint")
        event = EventType(raw["event"])
        if ep:
            eid = "ep_" + hashlib.sha256(f"{case.id}|{ep}".encode()).hexdigest()[:10]
            endpoint = EndpointRecord(
                endpoint_id=eid,
                repo_id=AGENT,
                name=ep.get("name", f"{AGENT} › {raw.get('tool') or event.value}"),
                position=ep.get("position", "outlet"),
                kind=ep["kind"],
                sensor_profile=ep.get("sensors")
                or profile_for(ep["kind"], ep.get("position", "outlet")),
            )
        tokens = raw.get("tokens") or {}
        attrs = {"telltale.agent": AGENT, **(raw.get("attrs") or {})}
        span = SpanRecord(
            span_id=hashlib.sha256(f"{case.id}|span|{i}".encode()).hexdigest()[:16],
            trace_id=hashlib.sha256(case.id.encode()).hexdigest()[:32],
            session_id=f"eval-{case.id}",
            endpoint_id=endpoint.endpoint_id if endpoint else None,
            event_type=event,
            tool_name=raw.get("tool"),
            loop_step=raw.get("step"),
            input_tokens=tokens.get("input"),
            output_tokens=tokens.get("output"),
            cache_read=tokens.get("cache_read"),
            cache_write=tokens.get("cache_write"),
            payload_hash=payload.payload_hash if payload else None,
            started_at=BASE + timedelta(seconds=i),
            attributes=attrs,
        )
        yield SensorContext(
            span=span,
            payload=payload,
            recent_spans=list(recent[-50:]),
            endpoint=endpoint,
            workspace_root=raw.get("workspace", "/workspace/repo"),
        )
        recent.append(span)


def _json(v: Any) -> str:
    import json  # noqa: PLC0415

    return json.dumps(v)


@dataclass
class CaseResult:
    case: Case
    predicted: bool
    severity: str | None
    labels: list[str]
    fallback: bool
    model_version: str | None
    latency_ms: list[float]
    errors: list[str]


def run_case(
    sensor: str,
    case: Case,
    *,
    registry: Any,
    overrides: dict[str, Any] | None = None,
) -> CaseResult:
    """Run only ``sensor`` (fresh engine per case) over the case's spans."""
    from telltale_sensors.config import load_sensor_config  # noqa: PLC0415
    from telltale_sensors.engine import Engine  # noqa: PLC0415
    from telltale_sensors.history import NoHistory, StaticHistory  # noqa: PLC0415

    history = StaticHistory({AGENT: case.history}) if case.history else NoHistory()
    cfg = load_sensor_config(overrides=overrides)
    lat: list[float] = []
    errors: list[str] = []
    fallback = False
    mv = None
    with Engine(registry=registry, config=cfg, history=history) as engine:
        for ctx in contexts(case):
            t0 = time.perf_counter()
            readings = engine.process(ctx)
            lat.append((time.perf_counter() - t0) * 1000)
            for r in readings:
                if r.label == "sensor_error":
                    errors.append(r.evidence.excerpt[:200] if r.evidence else "error")
                if r.sensor == sensor:
                    fallback = fallback or bool(r.fallback)
                    mv = r.model_version or mv
        found = [g for g in engine.findings() if g.finding.sensor == sensor]
    sev = None
    if found:
        sev = max((g.finding.severity for g in found), key=lambda s: SEVERITY_RANK[Severity(s)])
        sev = str(Severity(sev).value)
    return CaseResult(
        case=case,
        predicted=bool(found),
        severity=sev,
        labels=sorted({g.finding.label for g in found}),
        fallback=fallback,
        model_version=mv,
        latency_ms=lat,
        errors=errors,
    )


def registry_for(sensor: str) -> Any:
    from telltale_sensors.registry import Registry  # noqa: PLC0415

    full = Registry.discover()
    reg = Registry()
    factory = full._factories.get(sensor)  # noqa: SLF001 - no public accessor (M09 request)
    if factory is None:
        raise RuntimeError(f"sensor {sensor} not installed: {full.load_errors}")
    reg.register(sensor, factory)
    return reg


@contextlib.contextmanager
def without_secret_pattern(kind: str) -> Iterator[None]:
    """Weakened system: remove one secret pattern from ``core.patterns`` for the block."""
    from telltale_core import patterns  # noqa: PLC0415

    saved = patterns.SECRET_PATTERNS.pop(kind)
    try:
        yield
    finally:
        patterns.SECRET_PATTERNS[kind] = saved
