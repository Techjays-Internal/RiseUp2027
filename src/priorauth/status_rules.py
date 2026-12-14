"""Fixed, auditable rules that turn criterion results into a case status.

The model never picks the status. These rules run in the `set_status` code node.

Precedence: route_to_clinician > needs_more_info > ready_to_submit.

  * C4 met (red flag)          -> C2 and C3 forced to not_applicable (policy bypass)
  * C5 not_met                 -> route_to_clinician   + imaging_justification
  * C3 not_met after documented therapy (C2 met) -> route_to_clinician (symptoms improved)
  * C1/C2/C3/C5 insufficient   -> needs_more_info      + that criterion's missing item
  * C1/C2 not_met              -> needs_more_info      + that criterion's missing item
  * evidence step limit hit    -> a "ready" result is downgraded to route_to_clinician
  * otherwise                  -> ready_to_submit
"""
from __future__ import annotations

from typing import Any

from .data import load_policy


def apply_red_flag_bypass(results: list[dict[str, Any]], criteria: list[dict[str, Any]]) -> list[str]:
    """Mutates results in place. Returns guardrail notes."""
    notes = []
    by_id = {r["id"]: r for r in results}
    if by_id.get("C4", {}).get("status") != "met":
        return notes
    for c in criteria:
        if c.get("bypassed_by_red_flag") and c["id"] in by_id and by_id[c["id"]]["status"] != "not_applicable":
            r = by_id[c["id"]]
            notes.append(f"{c['id']} set to not_applicable (red flag present; was {r['status']})")
            r.setdefault("guardrail_notes", []).append("Bypassed by red flag (C4)")
            r["status"] = "not_applicable"
    return notes


def decide_status(results: list[dict[str, Any]], criteria: list[dict[str, Any]],
                  evidence_incomplete: bool = False,
                  tool_failures: int = 0, cost_capped: bool = False) -> tuple[str, str, list[dict[str, Any]]]:
    """Return (status, reason, missing_items)."""
    vocab = load_policy()["missing_items"]
    crit_by_id = {c["id"]: c for c in criteria}
    by_id = {r["id"]: r for r in results}
    missing: dict[str, dict[str, Any]] = {}
    route_reasons: list[str] = []
    info_reasons: list[str] = []

    def add_missing(cid: str) -> None:
        code = crit_by_id[cid].get("missing_item")
        if code and code not in missing:
            missing[code] = {"code": code, "label": vocab[code], "criterion": cid}

    for cid in ("C1", "C2", "C3", "C5"):
        st = by_id.get(cid, {}).get("status", "insufficient_evidence")
        if st == "not_met" and cid == "C5":
            route_reasons.append("recent lumbar MRI/CT without documented justification (C5)")
            add_missing(cid)
        elif st == "not_met" and cid == "C3" and by_id.get("C2", {}).get("status") in ("met", "not_applicable"):
            # Only meaningful when therapy happened: then "not met" means symptoms improved.
            route_reasons.append("symptoms improved after therapy (C3); clinical judgement needed")
        elif st in ("not_met", "insufficient_evidence"):
            info_reasons.append(f"{cid} {st.replace('_', ' ')}")
            add_missing(cid)

    if route_reasons:
        status, reason = "route_to_clinician", "; ".join(route_reasons)
    elif info_reasons:
        status, reason = "needs_more_info", "; ".join(info_reasons)
    else:
        status, reason = "ready_to_submit", "all criteria met or not applicable"
        if by_id.get("C4", {}).get("status") == "met":
            reason = "red flag present (C4); C2/C3 bypassed; remaining criteria met"

    if evidence_incomplete and status == "ready_to_submit":
        status = "route_to_clinician"
        reason = "evidence search hit the step limit before finishing; clinician to confirm"

    if cost_capped:
        return ("route_to_clinician", "per-run cost cap reached before the review finished; clinician to review "
                "the chart", list(missing.values()))

    # A lookup that failed (timeout, outage, malformed data) is not the same as a missing document:
    # don't ask the clinic for paperwork that may already be in the chart.
    if tool_failures and status == "needs_more_info":
        status = "route_to_clinician"
        reason = (f"{tool_failures} chart lookup(s) failed after retries, so '{reason}' may be a lookup "
                  f"failure rather than missing documentation; clinician to confirm")

    return status, reason, list(missing.values())
