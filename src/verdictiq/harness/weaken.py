"""Deliberately weakened agent modes, used ONLY to prove the eval suite can fail (Week 3).

Opt-in through `run_case(..., weaken=...)`, `run_evals(..., weaken=...)` and `verdictiq eval --weaken`.
`verdictiq run` has no such option, so a normal run can never be weakened. Every weakened run records a
`weaken` trace event at run start, and the eval report carries the mode in its header and filename.

Modes:
- no_investigate:    the investigate stage AND the code fallback are skipped. Failed lines get no explanation
                     evidence, so explainable lines fall through to MISMATCH (false alarms rise).
- no_amendment_tool: find_amendment is removed from the tool menu and from the fallback. Lines that only an
                     amendment explains stay unexplained.
- small_model:       the LLM is called with a smaller model id (VERDICTIQ_WEAK_MODEL, default claude/haiku).
                     With the mock LLM this is a no-op, but it is still recorded.
"""
from __future__ import annotations

import os

WEAKEN_MODES = ("no_investigate", "no_amendment_tool", "small_model")
DEFAULT_WEAK_MODEL = "claude/haiku"  # the SubAPI gateway's cheap model id (see .env.example)


def weak_model() -> str:
    return os.getenv("VERDICTIQ_WEAK_MODEL") or DEFAULT_WEAK_MODEL


def check_weaken(mode: str | None) -> str | None:
    """Validate a weaken mode; None / "" means the normal agent. A typo is a ValueError, never ignored."""
    if not mode:
        return None
    if mode not in WEAKEN_MODES:
        raise ValueError(f"unknown weaken mode {mode!r} (use {', '.join(WEAKEN_MODES)})")
    return mode


def disabled_tools(mode: str | None) -> frozenset[str]:
    """Tools removed from the investigation (menu, model calls and fallback) by this mode."""
    return frozenset({"find_amendment"}) if mode == "no_amendment_tool" else frozenset()
