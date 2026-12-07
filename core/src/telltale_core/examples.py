"""One valid example per core model, used by tests, docs (core/README.md) and other modules."""

from __future__ import annotations

from datetime import UTC, datetime

from telltale_core.models import (
    AgentAction,
    AgentFinding,
    AgentReport,
    EndpointRecord,
    Evidence,
    FilePatch,
    Finding,
    FindingState,
    FindingText,
    PayloadRecord,
    Reading,
    ScanReport,
    SensorContext,
    SessionRecord,
    Severity,
    SpanRecord,
    VerifyReport,
)
from telltale_core.schema import CaptureLayer, EndpointKind, EventType, NameSource, Position

T0 = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)


def evidence() -> Evidence:
    return Evidence(
        field="input", start=118, end=150, excerpt="key=[SECRET:aws_access_key:3fa1b2c9]"
    )


def reading() -> Reading:
    return Reading(
        reading_id="rd_0001",
        span_id="b7ad6b7169203331",
        session_id="t-demo",
        endpoint_id="ep_77d0e1",
        sensor="secret_leak",
        sensor_version="1.0.0",
        label="secret.aws_access_key",
        value=None,
        severity=Severity.HIGH,
        confidence=0.99,
        evidence=evidence(),
        created_at=T0,
    )


def finding() -> Finding:
    return Finding(
        finding_id="fd_0001",
        sensor="secret_leak",
        label="secret.aws_access_key",
        group_key="secret_leak|ep_77d0e1|secret.aws_access_key|3fa1b2c9",
        session_id="t-demo",
        endpoint_id="ep_77d0e1",
        severity=Severity.HIGH,
        confidence=0.99,
        state=FindingState.NEEDS_REVIEW,
        occurrences=2,
        first_reading="rd_0001",
        last_reading="rd_0002",
        step=3,
        text=FindingText(
            what="Credential sent to a model",
            why="An AWS access key in a prompt leaves your machine and may be logged by the "
            "provider",
            where="support-agent › llm, session t-demo, step 3",
            what_to_do="Rotate the key and keep secrets out of the agent's context",
        ),
        created_at=T0,
        updated_at=T0,
    )


def span() -> SpanRecord:
    return SpanRecord(
        span_id="b7ad6b7169203331",
        trace_id="0af7651916cd43dd8448eb211c80319c",
        parent_span_id="00f067aa0ba902b7",
        session_id="t-demo",
        endpoint_id="ep_77d0e1",
        event_type=EventType.LLM_CALL,
        name="chat claude",
        provider="anthropic",
        model="claude-sonnet",
        capture_layer=CaptureLayer.L1,
        input_tokens=1520,
        output_tokens=210,
        cache_read=0,
        cache_write=0,
        latency_ms=812.5,
        loop_step=3,
        commit_sha="a3f9c2",
        payload_hash="ph_9b1c2d",
        started_at=T0,
    )


def payload() -> PayloadRecord:
    return PayloadRecord(
        payload_hash="ph_9b1c2d",
        input_redacted="Use key=[SECRET:aws_access_key:3fa1b2c9] to list buckets",
        output_redacted="Listing buckets...",
        size_bytes=74,
        truncated=False,
        expires_at=datetime(2026, 12, 8, 9, 0, 0, tzinfo=UTC),
    )


def session() -> SessionRecord:
    return SessionRecord(
        session_id="t-demo",
        source="langgraph.thread_id",
        repo_id="support-agent",
        agent="support-agent",
        started_at=T0,
        ended_at=datetime(2026, 12, 1, 9, 4, 0, tzinfo=UTC),
        calls=41,
        input_tokens=18402,
        output_tokens=2210,
        cache_tokens=0,
        cost_usd=0.09,
    )


def endpoint() -> EndpointRecord:
    return EndpointRecord(
        endpoint_id="ep_7f3a91",
        repo_id="support-agent",
        name="support-agent › search_orders",
        description="Looks up a customer's past orders",
        position=Position.OUTLET,
        kind=EndpointKind.TOOL,
        file="src/tools.py",
        symbol="search_orders",
        layer=CaptureLayer.L3,
        data_categories=["customer_id", "order_history"],
        sensor_profile=["secret_leak", "prompt_injection", "loop_detector"],
        name_source=NameSource.LLM,
        name_locked=False,
        name_confidence=0.92,
        name_model="scanner-model",
        code_hash="9b1c4e",
        first_seen_scan="sc_8f21",
        named_at=T0,
    )


def sensor_context() -> SensorContext:
    return SensorContext(span=span(), payload=payload(), recent_spans=[span()], endpoint=endpoint())


def agent_report() -> AgentReport:
    return AgentReport(
        agent="discover.call_sites",
        inputs={"files": 12},
        findings=[
            AgentFinding(
                kind="llm_call",
                file="src/agent.py",
                line=41,
                symbol="plan_reply",
                source="rule",
                confidence=1.0,
            )
        ],
        actions=[AgentAction(action="mark_endpoint", reason="anthropic messages.create")],
        tokens_in=0,
        tokens_out=0,
        cost_usd=0.0,
        started_at=T0,
        finished_at=T0,
    )


def scan_report() -> ScanReport:
    return ScanReport(
        scan_id="sc_8f21",
        repo_id="support-agent",
        commit_sha="a3f9c2",
        type="full",
        status="succeeded",
        started_at=T0,
        finished_at=T0,
        branch="telltale/instrument-sc_8f21",
        coverage_before=0.0,
        coverage_after=1.0,
        endpoints=[endpoint()],
        patches=[FilePatch(file="src/tools.py", added_lines=3, removed_lines=0, diff="+...")],
        verify=VerifyReport(
            ast_ok=True,
            tests_passed=12,
            tests_total=12,
            smoke_spans=9,
            session_ok=True,
            endpoints_matched=4,
            endpoints_expected=4,
            attempts=1,
            passed=True,
        ),
        agent_reports=[agent_report()],
        tokens_in=4100,
        tokens_out=380,
        cost_usd=0.004,
    )


ALL = {
    "Evidence": evidence,
    "Reading": reading,
    "Finding": finding,
    "SpanRecord": span,
    "PayloadRecord": payload,
    "SessionRecord": session,
    "EndpointRecord": endpoint,
    "SensorContext": sensor_context,
    "AgentReport": agent_report,
    "ScanReport": scan_report,
}
