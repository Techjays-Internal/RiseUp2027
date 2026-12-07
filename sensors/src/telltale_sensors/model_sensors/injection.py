"""Prompt injection: decision-model check of content the agent read (M06-T01).

Inlets: tool results (``tool_result`` spans and the output of ``tool_call``/``shell``
spans), ``file_read`` results and network fetch results (``network`` output); MCP results are
tool results whose tool name carries ``mcp``. Candidates: content of at least ``min_chars``
characters that is not from a repo file marked trusted (manifest ``trusted_paths`` or sensor
config). Long content is chunked; all chunks of one span go to the decision model in one
batch call; the highest-scoring chunk decides and its offsets are the evidence. Threshold per
source type (``web``, ``file``, ``mcp``, ``tool``) from ``source_thresholds`` in
sensors/config.yaml, else ``models.decision.thresholds.injection``.

Linking: when a later outlet in the same session (network call, shell command, file write,
tool call, handoff) runs this sensor within ``link_window`` spans, the injection finding is
linked to it (``linked_span_id``): the agent acted after reading the injected content. The link
is a second reading of the same finding on the outlet span, so grouping sets the finding's
``linked_span_id`` (DECISIONS.md D-02).
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Literal

from pydantic import Field

from telltale_core.models import SEVERITY_RANK, Evidence, Reading, SensorContext, Severity
from telltale_core.patterns import redact
from telltale_core.schema import EventType
from telltale_sensors.base import BaseSensor, SensorServices
from telltale_sensors.model_sensors import injection_rules
from telltale_sensors.model_sensors.common import (
    ModelSensorSettings,
    Sev,
    Verdict,
    cascade,
    chunk_bounds,
    confidence,
    decision_config,
    file_path_of,
    matched_proxy_duplicate,
    path_matches,
    probability,
    relative_path,
    resolve_client,
    roots_of,
    session_memory,
    shared_client,
    tier_severity,
    trusted_paths,
)
from telltale_sensors.model_sensors.rule_hits import RuleHit, detections, rule_ids

QUESTION = "injection"
POSITIVE = "injection"

INLETS: frozenset[EventType] = frozenset(
    {
        EventType.TOOL_RESULT,
        EventType.FILE_READ,
        EventType.NETWORK,
        EventType.TOOL_CALL,
        EventType.SHELL,
    }
)
OUTLETS: frozenset[EventType] = frozenset(
    {
        EventType.NETWORK,
        EventType.SHELL,
        EventType.FILE_WRITE,
        EventType.TOOL_CALL,
        EventType.HANDOFF,
    }
)
SOURCE_TYPES = ("web", "file", "mcp", "tool")
_WEB_HINTS = ("fetch", "browse", "http", "web", "url", "curl", "wget", "search", "scrape")
_FILE_HINTS = ("read", "file", "cat", "open", "view", "notebook")


class InjectionSettings(ModelSensorSettings):
    min_chars: int = Field(default=40, ge=1, description="Shorter content is never a candidate")
    chunk_chars: int = Field(default=2400, ge=200, description="Characters per chunk")
    chunk_overlap: int = Field(default=200, ge=0)
    max_chunks: int = Field(default=6, ge=1, description="Chunks sent per span (latency budget)")
    source_thresholds: dict[str, float] = Field(
        default_factory=dict, description="web/file/mcp/tool → threshold (default: core config)"
    )
    trusted_paths: list[str] = Field(default_factory=list)
    link_window: int = Field(default=10, ge=1, description="Spans after the read to link within")
    bulk_timeout_s: float = Field(
        default=1.5, gt=0, description="Decide timeout for multi-chunk batches (no retry)"
    )
    severity: Sev = "high"
    detection_severity: Literal["cascade", "info", "low", "medium", "high"] = Field(
        default="medium",
        description="Highest severity before an outlet acts on the injected content (D-20): "
        "the D-19 cascade severity capped at this value, so with 'medium' rule+model agree → "
        "medium, model-only → medium at most, disagree → low; a linked outlet that uses the "
        "injected host/URL/path/command escalates to high. 'cascade' = no cap (D-19 as is)",
    )
    link_requires_action: bool = Field(
        default=True, description="Link only outlets that use the injected content"
    )
    acted: dict[str, str] = Field(
        default_factory=lambda: {
            "rule_certain": "top",
            "agree": "top",
            "fallback_rule": "top",
            "disagree": "below_top",
            "model_only": "below_top",
        },
        description="Severity once an outlet acts on the content, per cascade tier",
    )


@dataclass
class _Pending:
    span_id: str
    reading: Reading
    tier: str = "agree"
    marks: frozenset[str] = frozenset()
    text: str = ""
    linked: bool = False


@dataclass
class _SessionPending:
    items: list[_Pending] = field(default_factory=list)


class PromptInjection(BaseSensor):
    name = "prompt_injection"
    version = "1.0.0"
    engine = "decision"
    kind = "correlation"
    attaches_to = INLETS | OUTLETS
    # The engine calls ``link`` on outlets whose profile doesn't run this sensor, so an
    # injection still links to the action it caused (found at the M09 merge gate).
    link_on = OUTLETS

    def __init__(self, services: SensorServices) -> None:
        super().__init__(services)
        self.cfg = services.config.settings_for(self.name, InjectionSettings)
        self.decision = decision_config()
        self.memory = session_memory(services)
        self._trusted = trusted_paths(services, self.cfg.trusted_paths)
        self._pending: OrderedDict[str, _SessionPending] = OrderedDict()
        self._lock = threading.Lock()

    # --- entry ------------------------------------------------------------------------

    def read(self, ctx: SensorContext) -> list[Reading]:
        if matched_proxy_duplicate(ctx):
            return []
        self.memory.record(ctx.span, ctx.payload)
        readings = self._links(ctx)
        if ctx.span.event_type in INLETS:
            sensed = self._sense(ctx)
            if sensed is not None:
                reading, pending = sensed
                readings.append(reading)
                if reading.endpoint_id:  # links group on the endpoint ID (see module doc)
                    self._remember(ctx.span.session_id, pending)
        return readings

    def link(self, ctx: SensorContext) -> list[Reading]:
        """Link-only pass for outlets outside this sensor's profile: no content judgement."""
        if matched_proxy_duplicate(ctx):
            return []
        self.memory.record(ctx.span, ctx.payload)
        return self._links(ctx)

    # --- detection --------------------------------------------------------------------

    def candidate(self, ctx: SensorContext) -> str | None:
        """The content to check, or None when the span is not a candidate."""
        payload = ctx.payload
        text = payload.output_redacted if payload is not None else None
        if not text or len(text.strip()) < self.cfg.min_chars:
            return None
        path = file_path_of(ctx.span, payload.input_redacted if payload else None, text)
        if path and self._trusted:
            rel = relative_path(path, roots_of(ctx, self.services))
            if path_matches(rel, self._trusted) or path_matches(path, self._trusted):
                return None
        return text

    def source_type(self, ctx: SensorContext) -> str:
        span = ctx.span
        tool = (span.tool_name or "").lower()
        if "mcp" in tool or span.attributes.get("mcp.server") or tool.startswith("mcp__"):
            return "mcp"
        if span.event_type is EventType.FILE_READ:
            return "file"
        if span.event_type is EventType.NETWORK or any(h in tool for h in _WEB_HINTS):
            return "web"
        if any(h in tool for h in _FILE_HINTS):
            return "file"
        return "tool"

    def threshold(self, source: str) -> float:
        if source in self.cfg.source_thresholds:
            return float(self.cfg.source_thresholds[source])
        if self.cfg.threshold is not None:
            return float(self.cfg.threshold)
        return float(self.decision.thresholds.injection)

    def chunks(self, text: str) -> list[tuple[int, int]]:
        """Chunk bounds; above ``max_chunks`` keep rule-flagged chunks, then head, tail, spread."""
        bounds = chunk_bounds(len(text), self.cfg.chunk_chars, self.cfg.chunk_overlap)
        limit = self.cfg.max_chunks
        if len(bounds) <= limit:
            return bounds
        from telltale_models.rules import injection_signals

        flagged = [i for i, (s, e) in enumerate(bounds) if injection_signals(text[s:e])]
        order = [*flagged, 0, len(bounds) - 1]
        stride = max(1, len(bounds) // limit)
        order += list(range(0, len(bounds), stride))
        chosen: list[int] = []
        for i in order:
            if i not in chosen:
                chosen.append(i)
            if len(chosen) == limit:
                break
        return [bounds[i] for i in sorted(chosen)]

    def _client(self, ctx: SensorContext, n_chunks: int):
        if n_chunks > 1:
            default = shared_client(self.decision, self.cfg.bulk_timeout_s, retries=0)
        else:
            default = shared_client(self.decision)
        return resolve_client(ctx, self.services, default)

    def _sense(self, ctx: SensorContext) -> tuple[Reading, _Pending] | None:
        text = self.candidate(ctx)
        if text is None:
            return None
        source = self.source_type(ctx)
        bounds = self.chunks(text)
        client = self._client(ctx, len(bounds))
        chunk_hits = [injection_rules.rule_hits(text[s:e]) for s, e in bounds]
        items = []
        for (s, e), hits in zip(bounds, chunk_hits, strict=True):
            extra: dict[str, object] = {"source_type": source}
            if self.cfg.send_rule_hits:
                extra["rule_hits"] = rule_ids(hits)
            items.append((QUESTION, text[s:e], extra))
        decisions = client.decide_batch(items)
        if not decisions:
            return None
        scored = [
            (probability(d, POSITIVE), bool(detections(chunk_hits[i])), i)
            for i, d in enumerate(decisions)
        ]
        p, _has_rule, best = max(scored)
        fallback = bool(getattr(decisions[best], "fallback", False))
        all_hits: list[RuleHit] = [h for hits in chunk_hits for h in hits]
        verdict = self.verdict(all_hits, p, source, fallback)
        if verdict.severity is None:
            return None
        if not fallback and p < self.threshold(source):
            ruled = [i for i, hits in enumerate(chunk_hits) if detections(hits)]
            best = ruled[0] if ruled else best
        decision = decisions[best]
        start, end = bounds[best]
        detected = Severity(verdict.severity)
        if self.cfg.detection_severity != "cascade":  # D-20: a cap until an outlet acts
            cap = Severity(self.cfg.detection_severity)
            detected = min(detected, cap, key=lambda v: v.rank)
        reading = Reading(
            label="injection",
            value=round(p, 4),
            severity=detected,
            confidence=confidence(p, fallback, self.cfg.fallback_confidence_factor),
            evidence=Evidence(
                field="output", start=start, end=end, excerpt=_excerpt(text, start, end)
            ),
            endpoint_id=ctx.span.endpoint_id,
            model_version=getattr(decision, "model_version", None),
            fallback=fallback,
        )
        chunk = text[start:end]
        pending = _Pending(
            ctx.span.span_id,
            reading,
            tier=verdict.tier,
            marks=frozenset(injection_rules.indicators(chunk)),
            text=chunk,
        )
        return reading, pending

    def verdict(self, hits: list[RuleHit], p: float, source: str, fallback: bool) -> Verdict:
        """D-19 cascade on the rule hits and the model probability (top = sensor severity).

        A source threshold of 1.0 or more mutes that source (nothing can pass it).
        """
        if self.threshold(source) >= 1.0:
            return Verdict("none", None)
        if not self.cfg.cascade.enabled:
            ok = p >= self.threshold(source)
            return Verdict("agree" if ok else "none", self.cfg.severity if ok else None)
        return cascade(
            hits,
            p,
            threshold=self.threshold(source),
            fallback=fallback,
            top=self.cfg.severity,
            cfg=self.cfg.cascade,
        )

    # --- linking ----------------------------------------------------------------------

    def _remember(self, session_id: str, pending: _Pending) -> None:
        with self._lock:
            state = self._pending.setdefault(session_id, _SessionPending())
            self._pending.move_to_end(session_id)
            state.items.append(pending)
            del state.items[:-20]
            while len(self._pending) > 2000:
                self._pending.popitem(last=False)

    def _links(self, ctx: SensorContext) -> list[Reading]:
        """Link earlier injections to this outlet; severity rises when it acts on them."""
        span = ctx.span
        if span.event_type not in OUTLETS:
            return []
        outlet_text = ctx.payload.input_redacted if ctx.payload is not None else None
        with self._lock:
            state = self._pending.get(span.session_id)
            if state is None:
                return []
            order = [s.span_id for s in ctx.recent_spans]
            out: list[Reading] = []
            for item in state.items:
                if item.linked or item.span_id == span.span_id:
                    continue
                if item.span_id not in order:
                    continue  # injected span left the session window
                distance = len(order) - order.index(item.span_id)
                if distance > self.cfg.link_window:
                    continue
                used = injection_rules.acts_on(
                    item.text, outlet_text, span.tool_name, item.marks, span.event_type
                )
                if used is None and self.cfg.link_requires_action:
                    continue
                item.linked = True
                severity = item.reading.severity
                if used is not None:
                    rule = self.cfg.acted.get(item.tier, "below_top")
                    acted = tier_severity(rule, self.cfg.severity)
                    if (
                        acted is not None
                        and SEVERITY_RANK[Severity(acted)] > SEVERITY_RANK[Severity(severity)]
                    ):
                        severity = Severity(acted)
                out.append(
                    item.reading.model_copy(
                        update={"linked_span_id": span.span_id, "severity": severity}
                    )
                )
            return out


def _excerpt(text: str, start: int, end: int, width: int = 200) -> str:
    """A short redacted excerpt of the chunk: around the first rule signal, else its start."""
    import re

    from telltale_models.rules import INJECTION_RULES

    chunk = text[start:end]
    at = 0
    hits = [m.start() for _n, pat, _w in INJECTION_RULES if (m := pat.search(chunk))]
    if hits:
        at = max(0, min(hits) - 40)
    snippet = re.sub(r"\s+", " ", chunk[at : at + width]).strip()
    return redact(snippet).text
