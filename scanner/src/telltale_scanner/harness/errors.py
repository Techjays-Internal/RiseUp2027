"""Errors the model can act on, not stack traces (H03-T02; docs/harness/README.md).

Two channels feed an error back to Telltale's own model calls:

- the schema-repair re-ask (``telltale_core.llm.complete_structured``): the validation
  messages (``path: what is wrong``) and "reply with JSON matching the schema";
- the fix loop (patch ⇄ verify): earlier attempts' verify failures go into the next
  parse-mapping prompt (``harness.context.fit_history``).

``for_model`` turns one failure (which may hold a traceback, tool output or absolute work
paths) into a single line: *what failed*, *where* (repo-relative file:line) and *what to do*.
Tracebacks, work-dir paths and process noise never reach the prompt.
"""

from __future__ import annotations

import re

MAX_CHARS = 300

_TRACEBACK = "Traceback (most recent call last)"
_EXC_LINE = re.compile(
    r"^(?:[\w.]+\.)?(\w+(?:Error|Exception|Exit|Interrupt|Warning))(?::\s*(.*))?$"
)
_FRAME = re.compile(r'File "([^"]+)", line (\d+)')
_WORK_PATH = re.compile(r"(?:/[^\s:'\"]+)+/(?:patches|snapshots)/[^\s/:'\"]+/(?:attempt-\d+/)?")
_ABS_PATH = re.compile(r"(?:/(?:private|var|tmp|Users|home)[^\s:'\"]*/)")

# (pattern on the failure text, what to do) — first match wins
HINTS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(r"ModuleNotFoundError|ImportError|cannot import", re.I),
        "do not reference modules or names that are not in the repo; map only args.* / "
        "result.* paths",
    ),
    (
        re.compile(r"KeyError|AttributeError|IndexError|TypeError", re.I),
        "a parse path reads a field that is not there; use null for values you cannot "
        "see in the arguments or the return value",
    ),
    (
        re.compile(r"^AST:|non-Telltale change|line removed|unexpected line added", re.I),
        "only Telltale lines may change (decorators, init()); keep business code identical",
    ),
    (
        re.compile(r"^tests:", re.I),
        "the patch broke tests in the files named; leave those functions out",
    ),
    (
        re.compile(r"no span for decorated endpoint", re.I),
        "the decorated function did not run in the smoke run; drop its parse paths or use null",
    ),
    (
        re.compile(r"session", re.I),
        "spans must carry the session ID; do not change how the session is read",
    ),
    (re.compile(r"timed out|timeout", re.I), "the step timed out; ask for less in one step"),
]
DEFAULT_HINT = "avoid the paths that caused this failure"


def _from_traceback(text: str) -> tuple[str, str | None]:
    """``(ExcType: message, file:line)`` from the last exception in a traceback."""
    lines = [ln.rstrip() for ln in text.splitlines() if ln.strip()]
    exc = next((ln.strip() for ln in reversed(lines) if _EXC_LINE.match(ln.strip())), None)
    frames = _FRAME.findall(text)
    where = None
    if frames:
        f, line = frames[-1]
        where = f"{_relative(f)}:{line}"
    return (exc or (lines[-1].strip() if lines else "error")), where


def _relative(path: str) -> str:
    """Repo-relative (or ``site-packages/...``) path; work dirs and home paths dropped."""
    if "site-packages/" in path:
        return "site-packages/" + path.split("site-packages/", 1)[1]
    path = _WORK_PATH.sub("", path)
    if path.startswith("/"):
        path = _ABS_PATH.sub("", path)
    return path.lstrip("/")


def hint_for(text: str) -> str:
    for rx, hint in HINTS:
        if rx.search(text):
            return hint
    return DEFAULT_HINT


def for_model(failure: str, *, max_chars: int = MAX_CHARS) -> str:
    """One actionable line for a prompt: ``<what failed> [at <file:line>] | fix: <what to do>``."""
    text = str(failure or "").strip()
    if not text:
        return "unknown failure | fix: " + DEFAULT_HINT
    prefix = ""
    m = re.match(r"^(\w[\w ]{0,20}):\s", text)
    if m and _TRACEBACK in text:
        prefix = m.group(1) + ": "
    if _TRACEBACK in text:
        what, where = _from_traceback(text)
        what = prefix + what + (f" at {where}" if where else "")
    else:
        what = text.splitlines()[0]
    what = _WORK_PATH.sub("", what)
    what = _ABS_PATH.sub("", what)
    hint = hint_for(text)
    budget = max(40, max_chars - len(hint) - 8)
    if len(what) > budget:
        what = what[: budget - 1] + "…"
    return f"{what} | fix: {hint}"


__all__ = ["for_model", "hint_for"]
