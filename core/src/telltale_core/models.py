"""Data objects shared across Telltale (pydantic v2).

Field names follow LLD "Data model" so storage rows, API responses and sensor objects line up.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from telltale_core.schema import (
    CaptureLayer,
    EndpointKind,
    EndpointStatus,
    EventType,
    NameSource,
    Position,
)


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"

    @property
    def rank(self) -> int:
        return SEVERITY_RANK[self]


SEVERITY_RANK: dict[Severity, int] = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
}


class FindingState(StrEnum):
    NEEDS_REVIEW = "needs_review"
    SUSPICIOUS = "suspicious"
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"


class Verdict(StrEnum):
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"


class Evidence(_Model):
    """Where in a redacted payload the evidence sits, plus a short redacted excerpt."""

    field: str = Field(description="input, output, or an attribute name")
    start: int = Field(ge=0)
    end: int = Field(ge=0)
    excerpt: str = ""

    @model_validator(mode="after")
    def _end_after_start(self) -> Evidence:
        if self.end < self.start:
            raise ValueError("evidence end must be >= start")
        return self


class Reading(_Model):
    """One sensor's output for one span. Sensors fill label..linked_span_id; the engine
    fills the identifiers and timestamps."""

    label: str
    value: float | None = None
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    evidence: Evidence | None = None
    linked_span_id: str | None = None
    reading_id: str | None = None
    span_id: str | None = None
    session_id: str | None = None
    endpoint_id: str | None = None
    sensor: str | None = None
    sensor_version: str | None = None
    model_version: str | None = None
    fallback: bool = False
    created_at: datetime | None = None


class FindingText(_Model):
    """Finding explanation: what happened, why it is risky, where, what to do."""

    what: str
    why: str
    where: str
    what_to_do: str


class Finding(_Model):
    """Readings grouped by (sensor, endpoint, label, evidence hash) within a session."""

    finding_id: str
    sensor: str
    label: str
    group_key: str
    session_id: str
    endpoint_id: str | None = None
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)
    state: FindingState = FindingState.NEEDS_REVIEW
    occurrences: int = Field(default=1, ge=1)
    first_reading: str | None = None
    last_reading: str | None = None
    text: FindingText | None = None
    step: int | None = None
    linked_span_id: str | None = None
    verdict: Verdict | None = None
    verdict_by: str | None = None
    verdict_at: datetime | None = None
    verdict_note: str | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SpanRecord(_Model):
    """A normalised span row (no raw content; content lives in PayloadRecord)."""

    span_id: str
    trace_id: str
    parent_span_id: str | None = None
    session_id: str
    endpoint_id: str | None = None
    event_type: EventType
    name: str | None = None
    provider: str | None = None
    model: str | None = None
    tool_name: str | None = None
    capture_layer: CaptureLayer | None = None
    input_tokens: int | None = Field(default=None, ge=0)
    output_tokens: int | None = Field(default=None, ge=0)
    cache_read: int | None = Field(default=None, ge=0)
    cache_write: int | None = Field(default=None, ge=0)
    latency_ms: float | None = Field(default=None, ge=0)
    status: Literal["ok", "error"] = "ok"
    loop_step: int | None = None
    commit_sha: str | None = None
    payload_hash: str | None = None
    started_at: datetime
    attributes: dict[str, Any] = Field(default_factory=dict)


class PayloadRecord(_Model):
    """Redacted input/output content, stored apart from spans with its own retention."""

    payload_hash: str
    input_redacted: str | None = None
    output_redacted: str | None = None
    size_bytes: int = Field(default=0, ge=0)
    truncated: bool = False
    file_ref: str | None = None
    expires_at: datetime | None = None


class SessionRecord(_Model):
    session_id: str
    source: str
    repo_id: str | None = None
    agent: str | None = None
    started_at: datetime
    ended_at: datetime | None = None
    calls: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    cache_tokens: int = Field(default=0, ge=0)
    cost_usd: float | None = Field(default=None, ge=0)


class EndpointRecord(_Model):
    endpoint_id: str
    repo_id: str
    name: str
    description: str = ""
    position: Position
    kind: EndpointKind
    file: str | None = None
    symbol: str | None = None
    layer: CaptureLayer | None = None
    data_categories: list[str] = Field(default_factory=list)
    sensor_profile: list[str] = Field(default_factory=list)
    name_source: NameSource = NameSource.RULE
    name_locked: bool = False
    name_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    name_model: str | None = None
    code_hash: str | None = None
    status: EndpointStatus = EndpointStatus.ACTIVE
    first_seen_scan: str | None = None
    named_at: datetime | None = None
    calls: int = Field(default=0, ge=0)


class SensorContext(_Model):
    """Everything a sensor may read for one span."""

    model_config = ConfigDict(extra="forbid", arbitrary_types_allowed=True)

    span: SpanRecord
    payload: PayloadRecord | None = None
    recent_spans: list[SpanRecord] = Field(default_factory=list, max_length=50)
    endpoint: EndpointRecord | None = None
    workspace_root: str | None = None
    decide: Any = Field(default=None, exclude=True, description="Decision model client")


class AgentFinding(_Model):
    """One item a scanner node found (file, line, source, confidence)."""

    kind: str
    file: str | None = None
    line: int | None = Field(default=None, ge=1)
    symbol: str | None = None
    source: Literal["rule", "llm"] = "rule"
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)
    detail: dict[str, Any] = Field(default_factory=dict)


class AgentAction(_Model):
    action: str
    reason: str
    file: str | None = None


class AgentReport(_Model):
    """Report every scanner node writes: inputs, findings, actions, cost, errors."""

    agent: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    findings: list[AgentFinding] = Field(default_factory=list)
    actions: list[AgentAction] = Field(default_factory=list)
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None


class FilePatch(_Model):
    file: str
    added_lines: int = Field(default=0, ge=0)
    removed_lines: int = Field(default=0, ge=0)
    diff: str = ""


class VerifyReport(_Model):
    ast_ok: bool
    ast_violations: list[str] = Field(default_factory=list)
    tests_passed: int = Field(default=0, ge=0)
    tests_total: int = Field(default=0, ge=0)
    baseline_failures: list[str] = Field(default_factory=list)
    smoke_spans: int = Field(default=0, ge=0)
    session_ok: bool = False
    endpoints_matched: int = Field(default=0, ge=0)
    endpoints_expected: int = Field(default=0, ge=0)
    attempts: int = Field(default=1, ge=1)
    passed: bool = False
    failures: list[str] = Field(default_factory=list)


class ScanReport(_Model):
    """Final report of one scan (full, diff or targeted)."""

    scan_id: str
    repo_id: str
    commit_sha: str
    type: Literal["full", "diff", "targeted"]
    status: Literal["running", "succeeded", "failed", "needs_human", "no_change"]
    started_at: datetime
    finished_at: datetime | None = None
    branch: str | None = None
    coverage_before: float | None = Field(default=None, ge=0.0, le=1.0)
    coverage_after: float | None = Field(default=None, ge=0.0, le=1.0)
    endpoints: list[EndpointRecord] = Field(default_factory=list)
    patches: list[FilePatch] = Field(default_factory=list)
    verify: VerifyReport | None = None
    gaps: list[str] = Field(default_factory=list)
    regression_alerts: list[str] = Field(default_factory=list)
    agent_reports: list[AgentReport] = Field(default_factory=list)
    tokens_in: int = Field(default=0, ge=0)
    tokens_out: int = Field(default=0, ge=0)
    cost_usd: float = Field(default=0.0, ge=0)


# Models whose JSON schemas are exported to core/schemas/ (`make schemas`).
EXPORTED_MODELS: tuple[type[BaseModel] | type[StrEnum], ...] = (
    Evidence,
    Reading,
    Finding,
    FindingState,
    Severity,
    SensorContext,
    EndpointRecord,
    SessionRecord,
    SpanRecord,
    ScanReport,
    AgentReport,
)
