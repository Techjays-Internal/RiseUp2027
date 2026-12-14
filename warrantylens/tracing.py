"""Langfuse tracing, next to our own trace (comparison track).

Our harness already writes its own trace (traces/*.json, shown live in the UI). This module sends the
same run to Langfuse as well, so the two can be compared:

- PydanticAI's built-in OpenTelemetry instrumentation creates the spans (agent run, each model call
  with tokens, each tool call). We write none of that by hand: that is the library's job.
- We open one parent observation per claim and attach what only our harness knows: the guards that
  fired, the final status, our cost estimate and the grounding result.

Turned on when LANGFUSE_PUBLIC_KEY and LANGFUSE_SECRET_KEY are set. WL_LANGFUSE=off turns it off.
"""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager

_lock = threading.Lock()
_client = None
_failed = None


def enabled() -> bool:
    return (os.environ.get("WL_LANGFUSE", "on").lower() != "off"
            and bool(os.environ.get("LANGFUSE_PUBLIC_KEY")) and bool(os.environ.get("LANGFUSE_SECRET_KEY")))


def client():
    """The Langfuse client, created once. Returns None if Langfuse is off or could not start."""
    global _client, _failed
    if not enabled() or _failed:
        return None
    with _lock:
        if _client is None:
            try:
                from langfuse import Langfuse
                from pydantic_ai import Agent

                host = os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST")
                _client = Langfuse(base_url=host, environment=os.environ.get("WL_ENV", "development"))
                # Every PydanticAI agent now emits OpenTelemetry spans, which Langfuse receives.
                Agent.instrument_all()
            except Exception as e:  # tracing must never break a run
                _failed = f"{type(e).__name__}: {e}"
                return None
    return _client


def status() -> dict:
    host = os.environ.get("LANGFUSE_BASE_URL") or os.environ.get("LANGFUSE_HOST") or "https://cloud.langfuse.com"
    return {"enabled": enabled(), "host": host, "error": _failed}


class _Handle:
    """What run_claim gets back: lets it attach the outcome and read the trace URL."""

    def __init__(self, lf=None, span=None):
        self.lf, self.span, self.url, self.trace_id = lf, span, None, None

    def finish(self, trace: dict) -> None:
        if not self.span:
            return
        try:
            decision = trace.get("decision") or {}
            status = trace["status"]
            level = "DEFAULT" if status == "COMPLETED" else "WARNING" if status in ("BLOCKED", "STOPPED") else "ERROR"
            for g in trace.get("guards", []):
                self.lf.create_event(name=f"guard: {g['kind']}", metadata=g,
                                     level="WARNING" if g["kind"] not in ("tool_retry",) else "DEFAULT")
            self.span.update(
                output={"status": status, "decision": decision.get("decision"), "reason_code": decision.get("reason_code"),
                        "amount": decision.get("amount"), "supplier": decision.get("supplier"),
                        "grounding_errors": trace.get("grounding_errors"), "draft": bool(trace.get("draft"))},
                level=level, status_message=(trace.get("error") or (trace.get("stopped") or {}).get("message")),
                metadata={"run_id": trace["run_id"], "totals": trace["totals"], "faults": trace.get("faults"),
                          "retry_engine": trace.get("retry_engine"), "guards": len(trace.get("guards", []))},
            )
        except Exception:
            pass


@contextmanager
def langfuse_run(claim_id: str, run_id: str, faults: dict, retry_engine: str):
    """Wrap one claim run in a Langfuse trace. Yields a handle; a no-op when Langfuse is off."""
    lf = client()
    if lf is None:
        yield _Handle()
        return
    handle = _Handle(lf)
    try:
        from langfuse import propagate_attributes

        tags = ["warrantylens", f"retry:{retry_engine}"] + (["fault-test"] if faults else [])
        with lf.start_as_current_observation(name=f"claim {claim_id}", as_type="agent",
                                             input={"claim_id": claim_id, "faults": faults}) as span, \
                propagate_attributes(session_id=claim_id, tags=tags, trace_name=f"claim {claim_id}",
                                     metadata={"run_id": run_id}):
            handle.span = span
            handle.trace_id = lf.get_current_trace_id()
            yield handle
    finally:
        try:
            lf.flush()
            if handle.trace_id:
                handle.url = lf.get_trace_url(trace_id=handle.trace_id)
        except Exception:
            pass
