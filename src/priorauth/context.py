"""Context management for the evidence loop.

What the model sees on each gather_evidence call:
- system prompt (fixed): role, the guardrails, this insurer's criteria C1–C5 with parameters, tool rules
- the conversation so far: its own tool requests and the tool results
Fetched on demand, never preloaded: chart records (search_chart) and full note text (read_note).

Everything the model has retrieved is also kept in graph state (`evidence`), with full content.
The evaluate step reads that list, not the conversation. So once the conversation grows past
CONTEXT_BUDGET_TOKENS, older tool results can be shrunk to one line each (ids + counts) without
losing anything the packet needs: the model can still cite every id, and evaluate still sees the content.
"""
from __future__ import annotations

import json
import os
from typing import Any


def context_budget_tokens() -> int:
    return int(os.getenv("CONTEXT_BUDGET_TOKENS", "8000"))


def estimate_tokens(messages: list[dict[str, Any]]) -> int:
    """Rough size of a prompt: 4 characters per token. Good enough to decide when to compact."""
    return sum(len(json.dumps(m, default=str)) for m in messages) // 4


def _shrink(content: str) -> str | None:
    """One-line stand-in for a tool result, or None if it is already small or already compacted."""
    if len(content) <= 300:
        return None
    try:
        obj = json.loads(content)
    except json.JSONDecodeError:
        return json.dumps({"compacted": True, "preview": content[:200]})
    if not isinstance(obj, dict) or obj.get("compacted"):
        return None
    if "results" in obj:
        return json.dumps({"compacted": True, "search_id": obj.get("search_id"), "resource_type": obj.get("resource_type"),
                           "query": obj.get("query"), "count": obj.get("count"),
                           "result_ids": [r.get("id") for r in obj.get("results", []) if isinstance(r, dict)]})
    if "text" in obj:
        return json.dumps({"compacted": True, "note_id": obj.get("note_id"),
                           "note": "full text already read and kept in evidence; cite the note_id"})
    return json.dumps({"compacted": True, "preview": content[:200]})


def compact(messages: list[dict[str, Any]], budget: int | None = None) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    """Shrink older tool results (oldest first) until the prompt fits the budget.

    The newest turn's tool results are never touched: the model has not read them yet.
    Returns (messages, stats) where stats is None if nothing was compacted.
    """
    budget = budget or context_budget_tokens()
    before = estimate_tokens(messages)
    if before <= budget:
        return messages, None
    last_request = max((i for i, m in enumerate(messages) if m.get("role") == "assistant" and m.get("tool_calls")),
                       default=len(messages))
    out = [dict(m) for m in messages]
    shrunk = 0
    for i, m in enumerate(out):
        if i >= last_request or m.get("role") != "tool":
            continue
        small = _shrink(m.get("content") or "")
        if small is not None:
            out[i]["content"] = small
            shrunk += 1
            if estimate_tokens(out) <= budget:
                break
    if not shrunk:
        return messages, None
    return out, {"tokens_before": before, "tokens_after": estimate_tokens(out), "budget": budget,
                 "tool_results_compacted": shrunk}
