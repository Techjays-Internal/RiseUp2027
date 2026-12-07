"""Code-only recommendation: one concrete next action per verdict. No LLM involved."""
from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel

from .models import RecommendationKind, RuleResult, Verdict  # RecommendationKind lives in models (Expected uses it)

if TYPE_CHECKING:  # graph imports this module; avoid a circular import
    from .graph import GraphState

__all__ = ["Recommendation", "RecommendationKind", "recommend"]


class Recommendation(BaseModel):
    kind: RecommendationKind
    text: str


def _flagged(state: GraphState) -> list[RuleResult]:
    return [r for r in state.get("rule_results", []) if r.status == "fail"]


def _explained_by(state: GraphState) -> str:
    """Amendment / credit note numbers from the evidence clauses of explained investigation steps."""
    names: list[str] = []
    for inv in state.get("investigations", []):
        for step in inv.steps:
            if step.outcome != "explained":
                continue
            for ev in step.evidence:
                for part in (ev.clause or "").split(","):
                    name = part.split(" / ")[0].strip()  # "A1 / Schedule A, clause 3.1" -> "A1"
                    if name and name not in names:
                        names.append(name)
    return ", ".join(names)


def _review_reason(state: GraphState) -> str:
    warnings = state.get("warnings")
    if warnings:
        return str(warnings[0])
    for r in state.get("rule_results", []):
        if r.status == "needs_review":
            return r.calculation or r.description
    for inv in state.get("investigations", []):
        if inv.resolution == "error":  # fixed code text: never echo raw tool or LLM error strings
            return "a check could not be completed (see trace)"
        if inv.resolution == "conflict":
            return inv.summary
    return "the checks were inconclusive"


def recommend(state: GraphState) -> Recommendation:
    v: Verdict = state["verdict"]
    inv = state["bundle"].invoice
    if v == Verdict.PASS:
        return Recommendation(kind="ok_to_pay", text="OK to pay.")
    if v == Verdict.PASS_EXPLAINED:
        by = _explained_by(state)
        return Recommendation(kind="ok_to_pay", text="OK to pay." + (f" Explained by {by}." if by else ""))
    if v == Verdict.CANNOT_CHECK:
        if state.get("contract") is None:
            why = state.get("connect_note", "no contract found")
            return Recommendation(kind="cannot_check", text=f"Cannot check: {why}. Find the contract first.")
        gaps = [r for r in state.get("rule_results", []) if r.status == "cannot_check"]
        why = (gaps[0].calculation or gaps[0].description) if gaps else "required data is missing"
        return Recommendation(kind="cannot_check", text=f"Cannot check: {why}. Find the missing contract terms first.")
    if v == Verdict.MISMATCH:
        over = state.get("overcharge", 0.0) or 0.0
        if over > 0:
            return Recommendation(kind="hold_payment", text=f"Hold payment; ask {inv.vendor} for a credit note "
                                                           f"of {over:.2f} {inv.currency}.")
        ids = set(state.get("failed_rules", []))
        if "R4" in ids:
            return Recommendation(kind="duplicate", text=f"Do not pay: duplicate of {inv.invoice_number} "
                                                         f"already in the ledger.")
        if ids & {"R2", "R3"}:
            return Recommendation(kind="corrected_invoice",
                                  text="Ask the vendor for a corrected invoice: totals do not add up.")
        bad = _flagged(state)
        if bad:
            return Recommendation(kind="confirm_contract",
                                  text=f"Confirm the contract and vendor before paying: {bad[0].description}.")
    return Recommendation(kind="review", text=f"Send to a reviewer: {_review_reason(state)}.")
