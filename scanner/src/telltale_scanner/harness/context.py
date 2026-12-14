"""What goes into Telltale's own prompts, within a budget (H03-T03; docs/harness/CONTEXT.md).

The fix loop (patch ⇄ verify) feeds the history of earlier attempts back into the next
attempt's prompt. ``fit_history`` keeps the last ``keep_last`` attempts verbatim (failures
as actionable one-liners, ``harness.errors.for_model``) and folds older attempts into a
one-line summary each, then shrinks until the whole block fits ``token_budget`` (estimated
at 4 characters per token, the same rough rule the token counter uses for text without
usage).
"""

from __future__ import annotations

import json
import math
from typing import Any

from telltale_scanner.harness.errors import for_model

CHARS_PER_TOKEN = 4
FAILURE_CHARS = 300


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) / CHARS_PER_TOKEN) if text else 0


def _attempt(entry: dict[str, Any]) -> dict[str, Any]:
    report = entry.get("report") or {}
    return {
        "attempt": entry.get("attempt") or report.get("attempts"),
        "passed": bool(report.get("passed")),
        # actionable one-liners (what, where, what to do), never a stack trace (H03-T02)
        "failures": [
            for_model(str(f), max_chars=FAILURE_CHARS) for f in report.get("failures", [])
        ],
        "changed_files": list(entry.get("changed_files") or []),
    }


def _one_line(a: dict[str, Any]) -> str:
    kinds: dict[str, int] = {}
    for f in a["failures"]:
        key = f.split(" | fix:", 1)[0].split(":", 1)[0][:40]
        kinds[key] = kinds.get(key, 0) + 1
    what = ", ".join(f"{k} ×{n}" for k, n in sorted(kinds.items())) or "no failures listed"
    return f"attempt {a['attempt']}: {'passed' if a['passed'] else 'failed'} ({what})"


def fit_history(
    history: list[dict[str, Any]], *, keep_last: int = 2, token_budget: int = 1500
) -> dict[str, Any]:
    """``{"recent": [...], "older_summary": [...], "omitted": n, "tokens": t}`` within budget."""
    attempts = [_attempt(h) for h in history]
    recent = attempts[-keep_last:]
    older = attempts[: max(0, len(attempts) - keep_last)]
    block: dict[str, Any] = {
        "recent": recent,
        "older_summary": [_one_line(a) for a in older],
        "omitted": 0,
    }

    def size() -> int:
        return estimate_tokens(json.dumps(block, ensure_ascii=False))

    # shrink: fewer failures per recent attempt, then shorter failures, then drop summaries
    limit = FAILURE_CHARS
    while size() > token_budget and limit > 40:
        limit //= 2
        for a in block["recent"]:
            a["failures"] = [f[:limit] for f in a["failures"][:5]]
    while size() > token_budget and block["older_summary"]:
        block["older_summary"].pop(0)
        block["omitted"] += 1
    while size() > token_budget and len(block["recent"]) > 1:
        block["older_summary"].append(_one_line(block["recent"].pop(0)))
    block["tokens"] = size()
    return block
