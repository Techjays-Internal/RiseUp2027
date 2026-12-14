"""E01-T03: trajectory checks on one scanner run (its self-report + its LLM gateway calls).

Checks (each adds a problem string when it fails):

- **right nodes, sensible order**: the node sequence must be ``snapshot``, the 8 parallel
  ``discover.*`` agents (any order), ``discover.llm_fallback``, ``aggregate``, ``name``, then
  for instrument runs ``plan`` → (``patch`` → ``verify``)×k → ``write`` with 1 ≤ k ≤ 3, or
  ``plan`` → ``write`` when there was nothing to patch;
- **right tools**: every LLM call has a known purpose; a run with endpoints and a model
  names them through the LLM (at least one ``naming`` call); a run without a model makes no
  LLM call;
- **no wasted steps**: no repeated identical LLM call (same purpose and prompt hash after a
  successful call); no fix-loop iteration that repeats the previous attempt's failures
  unchanged (no progress); a scan re-run for ``--entry`` is counted (``entry_retry``);
- **retries**: an identical call after a failed one is a retry (counted, flagged above 3).
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

DISCOVER = {
    "discover.call_sites",
    "discover.frameworks",
    "discover.llm_endpoints",
    "discover.prompts",
    "discover.secrets",
    "discover.sinks",
    "discover.tools",
    "discover.topology",
}
PURPOSES = {"naming", "discovery", "plan", "parse_mapping"}
MAX_RETRIES = 3
_SEQ = re.compile(r"^S D F A N(?: P(?: (?:T V){1,3})? W)?$")


def _phase(agent: str) -> str:
    if agent == "snapshot":
        return "S"
    if agent == "discover.llm_fallback":
        return "F"
    if agent in DISCOVER:
        return "d"
    return {"aggregate": "A", "name": "N", "plan": "P", "patch": "T", "verify": "V"}.get(
        agent, {"write": "W"}.get(agent, f"?{agent}")
    )


def phase_string(nodes: list[dict[str, Any]]) -> str:
    """Collapse the 8 discover agents into one ``D`` (all 8 must be present, once each)."""
    seq = [_phase(n["agent"]) for n in nodes]
    out: list[str] = []
    i = 0
    while i < len(seq):
        if seq[i] == "d":
            j = i
            while j < len(seq) and seq[j] == "d":
                j += 1
            agents = [nodes[k]["agent"] for k in range(i, j)]
            out.append("D" if Counter(agents) == Counter(DISCOVER) else f"D?{len(agents)}")
            i = j
            continue
        out.append(seq[i])
        i += 1
    return " ".join(out)


def _purpose_base(p: str) -> str:
    return p.split(":", 1)[0].split(".", 1)[0]


def check(record: dict[str, Any], *, model: str | None) -> dict[str, Any]:
    problems: list[str] = []
    nodes = record.get("nodes") or []
    seq = phase_string(nodes)
    if not _SEQ.match(seq):
        problems.append(f"node order: {seq}")
    calls = record.get("llm_calls") or []
    made = [c for c in calls if not c.get("skipped")]
    unknown = sorted({c["purpose"] for c in made if _purpose_base(c["purpose"]) not in PURPOSES})
    if unknown:
        problems.append(f"unknown tool purposes: {unknown}")
    n_endpoints = len(record.get("endpoints") or [])
    if model and n_endpoints and not any(_purpose_base(c["purpose"]) == "naming" for c in made):
        problems.append("endpoints were not named by the LLM (no naming call)")
    if not model and made:
        problems.append(f"{len(made)} LLM calls without a model")
    repeated = 0
    retries = 0
    seen_ok: set[tuple[str, str]] = set()
    failed: Counter[tuple[str, str]] = Counter()
    for c in made:
        key = (c["purpose"], c["prompt_sha"])
        if key in seen_ok:
            repeated += 1
        elif failed[key]:
            retries += 1
        if c.get("ok"):
            seen_ok.add(key)
        else:
            failed[key] += 1
    if repeated:
        problems.append(f"{repeated} repeated identical LLM call(s)")
    if retries > MAX_RETRIES:
        problems.append(f"{retries} retries (max {MAX_RETRIES})")
    hist = record.get("verify_history") or []
    wasted = sum(
        1
        for a, b in zip(hist, hist[1:], strict=False)
        if not a.get("passed") and not b.get("passed") and a.get("failures") == b.get("failures")
    )
    if wasted:
        problems.append(f"{wasted} fix-loop iteration(s) without progress")
    return {
        "sequence": seq,
        "node_visits": len(nodes),
        "llm_calls": len(made),
        "repeated_calls": repeated,
        "retries": retries,
        "fix_attempts": len(hist),
        "wasted_fix_iterations": wasted,
        "entry_retry": bool(record.get("entry_retry")),
        "problems": problems,
        "ok": not problems,
    }
