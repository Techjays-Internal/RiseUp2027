"""Failure categories for Telltale's own agent runs (H03-T01; docs/harness/FAILURE_ANALYSIS.md).

``classify(result, ground_truth)`` turns one scan (a ``ScanResult``) into a list of
``Failure`` records, each with **exactly one** category. A failure that the harness recovered
from (a retried timeout, a repaired reply, a fix-loop attempt that a later attempt fixed) is
still a failure, marked ``recovered=True``. Consequences are not counted twice: an endpoint
that got a rule name *because* its model call failed is part of that call's failure, not a
second one.

Categories (``CATEGORIES``), with the RiseUp week-2 taxonomy each maps to:

====================  =====================================================  ================
key                   what                                                   playbook
====================  =====================================================  ================
wrong_path            the graph took a path that cannot finish (plan error,   wrong tool
                      a step not applicable, a crashed run)
needs_entry           no entry point for init(): the run stops and names the  gave up early
                      candidates and ``--entry`` (by design, M08-T01-B2)
invalid_name          the model's endpoint name/answer was rejected           hallucinated
                      (invalid format, unknown ID, low confidence)
discovery_miss        a ground-truth endpoint was not found                   gave up early
patch_failed          the patch could not be applied (node error)             bad arguments
verify_failed         a patched tree failed verify (AST, tests, smoke)        bad arguments
llm_timeout_error     LLM timeout or error (transient, auth, killed, no CLI)  tool error
malformed_output      the model's reply was empty or failed the JSON schema   bad arguments
budget_hit            a budget or cap stopped work (cost cap, step cap,       gave up early
                      naming budget)
looped                the loop guard stopped a repeating fix loop             looped
empty_result          nothing found where something was expected              gave up early
====================  =====================================================  ================
"""

from __future__ import annotations

from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any

CATEGORIES: dict[str, tuple[str, str]] = {
    "wrong_path": ("wrong tool or node path", "wrong tool"),
    "needs_entry": ("no entry point (needs --entry)", "gave up early"),
    "invalid_name": ("hallucinated or invalid endpoint name", "hallucinated"),
    "discovery_miss": ("discovery miss", "gave up early"),
    "patch_failed": ("patch fails to apply", "bad arguments"),
    "verify_failed": ("verify fails (tests or smoke)", "bad arguments"),
    "llm_timeout_error": ("LLM timeout or error", "tool error"),
    "malformed_output": ("malformed LLM output", "bad arguments"),
    "budget_hit": ("budget or cap hit", "gave up early"),
    "looped": ("loop detected", "looped"),
    "empty_result": ("empty result", "gave up early"),
}

LLM_ERRORS = {
    "LLMTimeout",
    "LLMTransient",
    "LLMCallFailed",
    "LLMAuthError",
    "LLMUnavailable",
    "LLMError",
}
REJECTED_NAME = "invalid or low-confidence model output"
NO_ENTRY = "no entry point detected"


@dataclass(frozen=True)
class Failure:
    category: str
    node: str
    detail: str
    recovered: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _calls(result: Any) -> list[Any]:
    return list(getattr(getattr(result, "runner", None), "calls", []) or [])


def _llm_failures(result: Any) -> list[Failure]:
    out: list[Failure] = []
    calls = _calls(result)
    for i, c in enumerate(calls):
        node = c.node or c.purpose
        # backoff retries inside one call: each retried error is a recovered LLM error
        for n in range(c.retries):
            out.append(
                Failure("llm_timeout_error", node, f"{c.purpose}: retried error #{n + 1}", True)
            )
        if c.ok:
            continue
        later_ok = any(d.ok and d.purpose == c.purpose and d.repair for d in calls[i + 1 : i + 3])
        if c.error_type == "LLMSchemaError":
            out.append(
                Failure("malformed_output", node, f"{c.purpose}: {c.error or ''}"[:200], later_ok)
            )
        elif c.error_type in LLM_ERRORS or c.error_type is None:
            out.append(
                Failure(
                    "llm_timeout_error",
                    node,
                    f"{c.purpose}: {c.error_type}: {c.error or ''}"[:200],
                )
            )
        else:
            out.append(Failure("llm_timeout_error", node, f"{c.purpose}: {c.error_type}"[:200]))
    return out


def _names(result: Any) -> list[Failure]:
    return [
        Failure("invalid_name", "name", f"{e.get('file')}:{e.get('symbol')}")
        for e in getattr(result, "endpoints", [])
        if REJECTED_NAME in str(e.get("name_reason") or "")
    ]


def _discovery(result: Any, gt: dict[str, Any] | None) -> list[Failure]:
    found = getattr(result, "endpoints", [])
    if gt is None:
        if not found:
            return [Failure("empty_result", "discover", "no endpoints found")]
        return []
    from telltale_scanner.discovery.groundtruth import score  # noqa: PLC0415

    s = score(found, gt)
    if s["expected"] and not found:
        return [Failure("empty_result", "discover", f"0 of {s['expected']} endpoints found")]
    return [Failure("discovery_miss", "discover", f"{f}:{sym} ({k})") for f, sym, k in s["fn"]]


def _graph(result: Any) -> list[Failure]:
    state = getattr(result, "state", {}) or {}
    harness = getattr(result, "harness", {}) or {}
    out: list[Failure] = []
    plan = state.get("plan") or {}
    if plan.get("error"):
        err = str(plan["error"])
        cat = "needs_entry" if err.startswith(NO_ENTRY) else "wrong_path"
        out.append(Failure(cat, "plan", err[:200]))
    for w in state.get("warnings", []):
        if w.startswith("patch failed"):
            out.append(Failure("patch_failed", "patch", w[:200]))
        elif w.startswith("verify failed"):
            out.append(Failure("verify_failed", "verify", w[:200]))
    history = state.get("verify_history") or []
    passed_later = any((h.get("report") or {}).get("passed") for h in history)
    for h in history:
        rep = h.get("report") or {}
        if not rep.get("passed"):
            fails = "; ".join(rep.get("failures") or [])[:200]
            out.append(Failure("verify_failed", "verify", fails or "verify failed", passed_later))
    kind = (harness.get("guard") or {}).get("stop_kind")
    stop = state.get("stop_reason") or ""
    if kind == "loop_detected" or stop.startswith("loop detected"):
        out.append(Failure("looped", "patch", stop[:200]))
    elif kind in ("cost_cap", "step_cap", "node_visit_cap"):
        out.append(
            Failure("budget_hit", (harness.get("guard") or {}).get("stopped_at") or "", stop[:200])
        )
    runner = getattr(result, "runner", None)
    for w in getattr(runner, "warnings", []) or []:
        if w.startswith("LLM budget ") and " reached" in w:
            out.append(Failure("budget_hit", "name", w[:200]))
    return out


def classify(result: Any, ground_truth: dict[str, Any] | None = None) -> list[Failure]:
    """Every failure in one scan, each with exactly one category."""
    return [
        *_llm_failures(result),
        *_names(result),
        *_discovery(result, ground_truth),
        *_graph(result),
    ]


def counts(failures: list[Failure], *, unrecovered_only: bool = False) -> dict[str, int]:
    c = Counter(f.category for f in failures if not (unrecovered_only and f.recovered))
    return {k: c.get(k, 0) for k in CATEGORIES}


__all__ = [
    "CATEGORIES",
    "NO_ENTRY",
    "Failure",
    "candidates_from_state",
    "classify",
    "counts",
    "entry_candidates",
    "next_action",
]


def entry_candidates(result: Any) -> list[str]:
    """The ``file[:function]`` candidates a "no entry point" stop names (its actionable hint)."""
    return candidates_from_state(getattr(result, "state", {}) or {})


def candidates_from_state(state: dict[str, Any]) -> list[str]:
    import re  # noqa: PLC0415

    err = str((state.get("plan") or {}).get("error") or "")
    if not err.startswith(NO_ENTRY):
        return []
    m = re.search(r"candidates: (.*?)\. Re-run", err)
    if not m:
        return []
    out = [c.split(" (", 1)[0].strip() for c in m.group(1).split(", ") if c.strip()]
    return [c for c in out if c != "none found"]


def next_action(state: dict[str, Any]) -> dict[str, Any] | None:
    """A stop the caller can act on, as data (H03: actionable, not a stack trace): for
    "no entry point", retry with the first candidate as ``--entry``."""
    cands = candidates_from_state(state)
    if not cands:
        return None
    return {
        "action": "retry_with_entry",
        "entry": cands[0],
        "candidates": cands,
        "why": "no entry point detected; Telltale does not guess where init() goes",
    }
