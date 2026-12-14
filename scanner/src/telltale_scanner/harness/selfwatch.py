"""Telltale watches itself (H03-T03/T04, DECISIONS.md H03 Q5: dogfooding).

``SelfWatch`` keeps a self-trace of one scan as Telltale's own span model (``SpanRecord`` +
``PayloadRecord``), the same shape the SDK sends for any watched agent:

- ``handoff`` span per graph node visit (``telltale-scanner › <node>``);
- ``file_read`` span for the untrusted repo text Telltale puts in a prompt (the
  ``<repo_data>`` block), so ``prompt_injection`` checks what Telltale itself reads;
- ``llm_call`` span per model call (tokens, model, cost), so ``token_counter`` counts it;
- ``tool_call`` span per fix-loop patch attempt (args = the patch's hash), so
  ``loop_detector`` sees an identical repeated attempt.

Each span runs through Telltale's own sensor engine (``telltale_sensors.Engine``) with a fixed
profile per span (loop_detector, token_counter, prompt_injection). Readings come back live:
a ``loop.repeat`` reading stops the run through the guard. The trace and its findings are
written to ``<work_dir>/selftrace/<scan_id>.jsonl`` and summarised in the scan report.
Spans are also emitted through OpenTelemetry when the SDK is installed (no-op otherwise).

Fail-open: if the sensors package is missing or a sensor fails, the scan carries on with a
warning; nothing here raises into the scan.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import threading
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import structlog

log = structlog.get_logger("telltale.scanner.selfwatch")

AGENT = "telltale-scanner"
SELF_SENSORS = ("loop_detector", "token_counter", "prompt_injection")
PAYLOAD_CHARS = 20_000
_DATA_RE = re.compile(r"<repo_data>\n(.*?)\n</repo_data>", re.S)

PROFILES = {
    "handoff": [],
    "file_read": ["prompt_injection"],
    "llm_call": ["token_counter"],
    "tool_call": ["loop_detector"],
    "tool_result": [],
}


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:16]


class SelfWatch:
    def __init__(
        self,
        scan_id: str,
        *,
        enabled: bool = True,
        loop_repeat: int = 2,
        out_dir: Path | None = None,
        on_reading: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.scan_id = scan_id
        self.session_id = f"telltale-self-{scan_id}"
        self.trace_id = uuid.uuid4().hex
        self.out_dir = out_dir
        self.on_reading = on_reading
        self.spans: list[dict[str, Any]] = []
        self.readings: list[dict[str, Any]] = []
        self.warnings: list[str] = []
        self._records: list[Any] = []  # SpanRecord history (recent window)
        self._lock = threading.Lock()
        self._engine: Any = None
        self._endpoints: dict[str, Any] = {}
        self.sensors_on = False
        if enabled:
            self._start_engine(loop_repeat)

    # --- engine ---------------------------------------------------------------------------

    def _start_engine(self, loop_repeat: int) -> None:
        try:
            from telltale_sensors.config import load_sensor_config  # noqa: PLC0415
            from telltale_sensors.engine import Engine  # noqa: PLC0415

            cfg = load_sensor_config(
                overrides={"sensors": {"loop_detector": {"repeat_threshold": loop_repeat}}}
            )
            self._engine = Engine(config=cfg)
            self.sensors_on = True
        except Exception as exc:  # sensors not installed or bad config: trace only
            self.warnings.append(f"self-watch sensors off: {type(exc).__name__}: {exc}"[:300])
            log.warning("selfwatch.sensors_off", error=str(exc)[:200])

    def _endpoint(self, event_type: str, name: str) -> Any:
        key = f"{event_type}|{name}"
        ep = self._endpoints.get(key)
        if ep is not None:
            return ep
        from telltale_core.models import EndpointRecord  # noqa: PLC0415

        kind = {
            "llm_call": "llm",
            "file_read": "file",
            "tool_call": "tool",
            "handoff": "handoff",
            "tool_result": "tool",
        }[event_type]
        position = {"file_read": "inlet", "tool_result": "inlet", "handoff": "junction"}.get(
            event_type, "outlet"
        )
        ep = EndpointRecord(
            endpoint_id=f"self_{_hash(key)[:8]}",
            repo_id=AGENT,
            name=f"{AGENT} › {name}"[:120],
            position=position,
            kind=kind,
            sensor_profile=PROFILES[event_type] or ["none"],
        )
        self._endpoints[key] = ep
        return ep

    # --- recording ------------------------------------------------------------------------

    def record(
        self,
        event_type: str,
        name: str,
        *,
        input_text: str | None = None,
        output_text: str | None = None,
        tool_name: str | None = None,
        model: str | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        latency_ms: float | None = None,
        status: str = "ok",
        attributes: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """Add one span to the self-trace and run the self sensors on it. Never raises."""
        try:
            return self._record(
                event_type,
                name,
                input_text=input_text,
                output_text=output_text,
                tool_name=tool_name,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                latency_ms=latency_ms,
                status=status,
                attributes=attributes or {},
            )
        except Exception as exc:  # fail-open
            self.warnings.append(f"self-watch: {type(exc).__name__}: {exc}"[:300])
            return []

    def _record(self, event_type: str, name: str, **kw: Any) -> list[dict[str, Any]]:
        from telltale_core.models import PayloadRecord, SensorContext, SpanRecord  # noqa: PLC0415

        inp = (kw["input_text"] or "")[:PAYLOAD_CHARS] or None
        out = (kw["output_text"] or "")[:PAYLOAD_CHARS] or None
        phash = _hash(f"{inp}|{out}") if (inp or out) else None
        attrs = {"service.name": AGENT, "telltale.agent": AGENT, **kw["attributes"]}
        with self._lock:
            span = SpanRecord(
                span_id=uuid.uuid4().hex[:16],
                trace_id=self.trace_id,
                session_id=self.session_id,
                endpoint_id=self._endpoint(event_type, name).endpoint_id,
                event_type=event_type,
                name=name,
                provider="claude-code" if (kw["model"] or "").startswith("claude-code/") else None,
                model=kw["model"],
                tool_name=kw["tool_name"],
                input_tokens=kw["input_tokens"],
                output_tokens=kw["output_tokens"],
                latency_ms=kw["latency_ms"],
                status=kw["status"],
                payload_hash=phash,
                started_at=datetime.now(UTC),
                attributes=attrs,
            )
            payload = (
                PayloadRecord(
                    payload_hash=phash,
                    input_redacted=inp,
                    output_redacted=out,
                    size_bytes=len((inp or "") + (out or "")),
                )
                if phash
                else None
            )
            recent = list(self._records[-50:])
            self._records.append(span)
            row = {
                "span_id": span.span_id,
                "event_type": event_type,
                "name": name,
                "tool_name": kw["tool_name"],
                "model": kw["model"],
                "input_tokens": kw["input_tokens"],
                "output_tokens": kw["output_tokens"],
                "latency_ms": kw["latency_ms"],
                "status": kw["status"],
                "attributes": kw["attributes"],
                "input_hash": _hash(inp) if inp else None,
                "at": span.started_at.isoformat(),
            }
            self.spans.append(row)
        _otel_span(span)
        if self._engine is None:
            return []
        ctx = SensorContext(
            span=span,
            payload=payload,
            recent_spans=recent,
            endpoint=self._endpoint(event_type, name),
        )
        found = []
        for r in self._engine.process(ctx):
            if r.label == "sensor_error":
                self.warnings.append(f"self-watch sensor error: {r.sensor}")
                continue
            item = {
                "sensor": r.sensor,
                "label": r.label,
                "severity": str(r.severity),
                "value": r.value,
                "span": name,
                "event_type": event_type,
                "excerpt": (r.evidence.excerpt if r.evidence else "")[:200],
                "fallback": r.fallback,
            }
            found.append(item)
        with self._lock:
            self.readings.extend(found)
        if self.on_reading is not None:
            for item in found:
                with contextlib.suppress(Exception):
                    self.on_reading(item)
        return found

    # --- helpers for the scanner's events -------------------------------------------------

    def node(self, node: str, detail: str = "") -> None:
        self.record("handoff", node, input_text=detail or node)

    def repo_data(self, purpose: str, prompt: str) -> list[dict[str, Any]]:
        """Record the untrusted repo data a prompt carries (a ``file_read`` span) *before* the
        model sees it, and return Telltale's own prompt_injection findings on it."""
        m = _DATA_RE.search(prompt or "")
        if not m:
            return []
        found = self.record(
            "file_read",
            f"repo_data:{purpose}",
            input_text=f"repo data for {purpose}",
            output_text=_unescape(m.group(1)),
            tool_name="read_repo",
        )
        return [f for f in found if f["sensor"] == "prompt_injection" and f["label"] != "linked"]

    def llm_call(
        self,
        purpose: str,
        prompt: str,
        reply: str,
        *,
        model: str | None,
        call: Any,
        data_recorded: bool = False,
    ) -> None:
        """The untrusted repo data in the prompt (file_read, unless already recorded by
        ``repo_data``), then the model call."""
        if not data_recorded:
            self.repo_data(purpose, prompt)
        self.record(
            "llm_call",
            purpose,
            input_text=prompt,
            output_text=reply,
            model=model,
            input_tokens=getattr(call, "tokens_in", None),
            output_tokens=getattr(call, "tokens_out", None),
            latency_ms=getattr(call, "latency_ms", None),
            status="ok" if getattr(call, "ok", True) else "error",
            attributes={
                "telltale.cost_usd": getattr(call, "cost_usd", 0.0),
                "telltale.node": getattr(call, "node", None),
                "telltale.retries": getattr(call, "retries", 0),
                "error.type": getattr(call, "error_type", None),
            },
        )

    def patch_attempt(self, attempt: int, feedback: Any, patch_sig: str) -> list[dict[str, Any]]:
        """The patch the fix loop hands to verify. Its args are the patch itself (files and
        diffs, hashed): the same patched tree verifies the same way, so an identical repeat is
        a loop even when the feedback text around it moved (line numbers, a longer exclude
        list). The feedback size is kept as an attribute."""
        args = json.dumps({"tool": "verify_patch", "patch": patch_sig}, sort_keys=True)
        fb = feedback or {}
        return self.record(
            "tool_call",
            "patch",
            input_text=args,
            tool_name="scanner.patch",
            attributes={
                "telltale.attempt": attempt,
                "telltale.feedback_errors": len(fb.get("errors") or []),
                "telltale.feedback_excluded": len(fb.get("exclude") or []),
            },
        )

    # --- results --------------------------------------------------------------------------

    def findings(self, min_severity: str = "low") -> list[dict[str, Any]]:
        order = ["info", "low", "medium", "high", "critical"]
        floor = order.index(min_severity)
        return [
            r
            for r in self.readings
            if r["severity"] in order and order.index(r["severity"]) >= floor
        ]

    def token_total(self) -> int:
        return int(sum(r["value"] or 0 for r in self.readings if r["label"] == "tokens"))

    def totals(self) -> dict[str, Any]:
        llm = [s for s in self.spans if s["event_type"] == "llm_call"]
        return {
            "spans": len(self.spans),
            "llm_calls": len(llm),
            "tokens_in": sum(s["input_tokens"] or 0 for s in llm),
            "tokens_out": sum(s["output_tokens"] or 0 for s in llm),
            "cost_usd": round(
                sum(float(s["attributes"].get("telltale.cost_usd") or 0) for s in llm), 6
            ),
        }

    def summary(self) -> dict[str, Any]:
        return {
            "sensors": list(SELF_SENSORS) if self.sensors_on else [],
            "trace": self.totals(),
            "token_counter_tokens": self.token_total(),
            "findings": self.findings(),
            "warnings": list(dict.fromkeys(self.warnings))[:10],
        }

    def write(self) -> Path | None:
        if self.out_dir is None:
            return None
        try:
            self.out_dir.mkdir(parents=True, exist_ok=True)
            path = self.out_dir / f"{self.scan_id}.jsonl"
            with path.open("w", encoding="utf-8") as fh:
                for s in self.spans:
                    fh.write(json.dumps({"span": s}, default=str) + "\n")
                for r in self.readings:
                    fh.write(json.dumps({"reading": r}, default=str) + "\n")
            return path
        except OSError as exc:
            self.warnings.append(f"self-trace not written: {exc}")
            return None

    def close(self) -> None:
        if self._engine is not None:
            with contextlib.suppress(Exception):
                self._engine.close()


def _unescape(text: str) -> str:
    return text.replace("<\\/", "</")


@contextlib.contextmanager
def otel_node(node: str) -> Iterator[None]:
    """An OpenTelemetry span around a node (LLM spans nest under it). No-op without OTel."""
    cm: Any = contextlib.nullcontext()
    try:
        from opentelemetry import trace  # noqa: PLC0415 - optional

        cm = trace.get_tracer("telltale.self").start_as_current_span(f"scanner.{node}")
    except Exception:
        pass
    with cm:
        yield


def _otel_span(span: Any) -> None:
    if span.event_type in ("llm_call",):  # the adapter already emits model-call spans
        return
    try:
        from opentelemetry import trace  # noqa: PLC0415 - optional

        tracer = trace.get_tracer("telltale.self")
        with tracer.start_as_current_span(f"{span.event_type} {span.name}") as s:
            s.set_attribute("telltale.event.type", str(span.event_type))
            s.set_attribute("gen_ai.conversation.id", span.session_id)
            if span.tool_name:
                s.set_attribute("gen_ai.tool.name", span.tool_name)
    except Exception:
        pass


@contextlib.contextmanager
def self_session(scan_id: str) -> Iterator[None]:
    """Telltale's own spans for a scan carry the scan ID as their session
    (``gen_ai.conversation.id``) through ``telltale.session``; a no-op without the SDK."""
    cm: Any = contextlib.nullcontext()
    try:
        import telltale  # noqa: PLC0415 - optional (M01 SDK)

        cm = telltale.session(scan_id)
    except Exception:
        pass
    with cm:
        yield
