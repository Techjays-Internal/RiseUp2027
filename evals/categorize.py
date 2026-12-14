"""Classify one run's trace events into failure categories (used by the eval report)."""
from __future__ import annotations

from verdictiq.trace import TraceEvent

CATEGORIES: tuple[str, ...] = ("wrong_tool", "bad_arguments", "gave_up_early", "looped", "hallucinated",
                               "budget_stop", "infra")


def categorize(events: list[TraceEvent]) -> list[str]:
    found: set[str] = set()
    fallback_seen = False
    for e in events:
        out = e.output if isinstance(e.output, str) else ""
        if e.kind == "tool_error":
            found.add({"unknown_tool": "wrong_tool", "invalid_args": "bad_arguments"}.get(e.meta.get("error_type"), ""))
        elif e.kind == "decision" and e.name == "loop_detected":
            found.add("looped")
        elif e.kind == "decision" and e.name == "fallback_completion":
            fallback_seen = True
        elif e.kind == "decision" and e.name == "fallback_template" and ("ungrounded" in out or "contradicted" in out):
            found.add("hallucinated")
        elif e.kind == "tool_call" and fallback_seen and out.startswith("[explained]"):
            found.add("gave_up_early")
        elif e.kind == "budget_stop":
            found.add("budget_stop")
        elif e.kind == "retry" or (e.kind == "error" and ("timed out" in (e.error or "") or "HTTP 5" in (e.error or ""))):
            found.add("infra")
    found.discard("")
    return sorted(found)
