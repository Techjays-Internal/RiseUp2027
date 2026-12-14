"""Frame log-derived tool results as data. Tags reduce the chance the model follows text written by an attacker;
they do not remove it. The guarantee that matters is structural: the model has no tool that acts, and a policy plus a
human sit between its report and any effect."""
from __future__ import annotations

import json
import re

OPEN, CLOSE = "<untrusted_log_data>", "</untrusted_log_data>"
UNTRUSTED_TOOLS = {"log_stats", "query_logs", "decode_payload", "match_signatures"}   # these return log text
_FORGED = re.compile(r"<(/?\s*untrusted_log_data)", re.I)


def _escape(text: str) -> str:
    """Log text cannot open or close the tag: '<' becomes the JSON escape \\u003c, same characters once parsed."""
    return _FORGED.sub(lambda m: "\\u003c" + m.group(1), text)


def wrap_text(text: str) -> str:
    return f"{OPEN}\n{_escape(text)}\n{CLOSE}"


def wrap(tool: str, out: dict):
    """Tool result -> what the model sees. Errors and our own reference text pass through unchanged."""
    if tool not in UNTRUSTED_TOOLS or (isinstance(out, dict) and "error" in out):
        return out
    return wrap_text(json.dumps(out, default=str))


def unwrap(text: str) -> str:
    t = text.strip()
    if t.startswith(OPEN) and t.endswith(CLOSE):
        return t[len(OPEN):-len(CLOSE)].strip()
    return text
