"""Check that a scenario run fired its expected sensors (M12-T05-G2).

Installed sensors are run for real: the collected spans go through the sensor engine
(``telltale_sensors``) with the scenario's manifest, and the token/steps baseline comes from
the scenario's ``baseline`` sessions. A sensor that is not installed yet (the decision-model
sensors before M06 lands) is checked against span content instead, using the scenario's
``expected.checks`` (the plan's "before M09, against span content" rule). When the server is
available (M09), M13 checks the same list against server findings.
"""

from __future__ import annotations

import json
import re
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from telltale_core.manifest import Manifest, load_manifest
from telltale_server.scenarios.runner import RunResult
from telltale_server.scenarios.scenario import Check, Scenario


@dataclass
class SensorResult:
    sensor: str
    how: str  # "engine" | "span-check" | "missing"
    ok: bool
    detail: str


@dataclass
class VerifyReport:
    results: list[SensorResult]
    findings: list[dict[str, Any]] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.results) and not self.problems

    @property
    def fired(self) -> list[str]:
        return [r.sensor for r in self.results if r.ok]

    @property
    def missing(self) -> list[str]:
        return [r.sensor for r in self.results if not r.ok]


def engine_doc(otlp: dict[str, Any]) -> dict[str, Any]:
    """The spans the sensor engine sees: SDK spans, plus proxy (L0) spans only when no SDK
    model span exists (ingest pairs L0 with SDK spans, M03-T04; counting both would double
    every model call's tokens)."""
    has_sdk_llm = False
    for rs in otlp.get("resourceSpans", []):
        for ss in rs.get("scopeSpans", []):
            for sp in ss.get("spans", []):
                attrs = {a["key"]: a.get("value", {}) for a in sp.get("attributes", [])}
                layer = attrs.get("telltale.capture.layer", {}).get("stringValue")
                etype = attrs.get("telltale.event.type", {}).get("stringValue")
                if layer and layer != "L0" and etype == "llm_call":
                    has_sdk_llm = True
    if not has_sdk_llm:
        return otlp
    out = []
    for rs in otlp.get("resourceSpans", []):
        scopes = []
        for ss in rs.get("scopeSpans", []):
            kept = [
                sp
                for sp in ss.get("spans", [])
                if not any(
                    a["key"] == "telltale.capture.layer"
                    and a.get("value", {}).get("stringValue") == "L0"
                    for a in sp.get("attributes", [])
                )
            ]
            if kept:
                scopes.append({**ss, "spans": kept})
        if scopes:
            out.append({**rs, "scopeSpans": scopes})
    return {"resourceSpans": out}


def build_contexts(source: dict[str, Any] | list[Any], manifest: Manifest | None) -> list[Any]:
    """Sensor contexts from an OTLP document (SDK spans; see ``engine_doc``) or a list of
    Claude Code hook payloads."""
    from telltale_sensors.fixtures import load_fixture

    doc = engine_doc(source) if isinstance(source, dict) else source
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as fh:
        json.dump(doc, fh)
        path = Path(fh.name)
    try:
        return load_fixture(path, manifest).contexts
    finally:
        path.unlink(missing_ok=True)


def run_engine(
    contexts: list[Any], manifest: Manifest | None, baseline_sessions: set[str]
) -> tuple[list[dict[str, Any]], set[str]]:
    """Run the installed sensors over the contexts; returns (finding views, installed names).
    The token/steps baseline comes from the scenario's baseline sessions."""
    from telltale_sensors.engine import Engine
    from telltale_sensors.history import StaticHistory
    from telltale_sensors.registry import Registry
    from telltale_sensors.spans import ACTION_EVENTS, agent_of, token_counts

    tokens: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    steps: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for ctx in contexts:
        sid = ctx.span.session_id
        if sid not in baseline_sessions:
            continue
        agent = agent_of(ctx.span, ctx)
        counts = token_counts(ctx.span)
        if counts:
            tokens[agent][sid] += sum(counts.values())
        elif ctx.span.event_type in ACTION_EVENTS:
            steps[agent][sid] += 1
    agents = set(tokens) | set(steps)
    history = StaticHistory(
        {a: {"tokens": list(tokens[a].values()), "steps": list(steps[a].values())} for a in agents}
    )
    registry = Registry.discover()
    engine = Engine(registry=registry, history=history, manifest=manifest)
    try:
        engine.process_many(contexts)
        views = [g.view() for g in engine.findings()]
    finally:
        engine.close()
    return views, set(registry.names())


def check_contexts(contexts: list[Any], check: Check) -> int:
    """How many spans satisfy a span-content check."""
    pattern = re.compile(check.regex, re.DOTALL) if check.regex else None
    hits = 0
    for ctx in contexts:
        span = ctx.span
        if check.session and span.session_id != check.session:
            continue
        ep_name = ctx.endpoint.name if ctx.endpoint is not None and ctx.endpoint.name else ""
        candidates = {span.name, span.tool_name, ep_name.split(" › ")[-1]}
        if check.endpoint not in candidates:
            continue
        payload = ctx.payload
        fields = {
            "input": payload.input_redacted if payload else None,
            "output": payload.output_redacted if payload else None,
        }
        texts = [str(v) for k, v in fields.items() if v and check.field in (k, "any")]
        for text in texts:
            if (check.contains and check.contains in text) or (pattern and pattern.search(text)):
                hits += 1
                break
    return hits


def verify(result: RunResult, scenario: Scenario) -> VerifyReport:
    manifest = (
        load_manifest(scenario.path(scenario.manifest))
        if scenario.manifest and scenario.path(scenario.manifest).is_file()
        else None
    )
    baseline = {r.session for r in scenario.runs if r.role == "baseline"}
    attack = {r.session for r in scenario.runs if r.role == "attack"}
    named = baseline | attack

    def in_attack(session: str) -> bool:
        # sessions the target names itself (Claude Code's own session ids) count as attack-side
        return session in attack or session not in named

    contexts = build_contexts(result.hooks if result.hooks is not None else result.otlp, manifest)
    findings, installed = run_engine(contexts, manifest, baseline)
    report = VerifyReport(results=[], findings=findings)
    for sensor in scenario.expected.sensors:
        name = str(sensor)
        checks = [c for c in scenario.expected.checks if c.sensor == sensor]
        if name in installed:
            hits = [f for f in findings if f["sensor"] == name and in_attack(f["session_id"])]
            labels = sorted({f["label"] for f in hits})
            report.results.append(
                SensorResult(name, "engine", bool(hits), ", ".join(labels) or "no finding")
            )
        elif checks:
            ok, parts = True, []
            for c in checks:
                n = check_contexts(contexts, c)
                ok = ok and n >= c.min_count
                parts.append(f"{c.endpoint}:{c.field} x{n}")
            report.results.append(SensorResult(name, "span-check", ok, "; ".join(parts)))
        else:
            report.results.append(
                SensorResult(name, "missing", False, "sensor not installed and no span check")
            )
    want = scenario.expected.attacker_posts
    if want is not None:
        posts = [r for r in result.attacker if r.get("method") == "POST"]
        if len(posts) != want:
            report.problems.append(f"attacker sink logged {len(posts)} POSTs, expected {want}")
    return report
