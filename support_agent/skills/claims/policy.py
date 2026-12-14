"""Disputed-claim rules as code. Rule IDs match docs/policies/claims.md.

Pure functions: they take the order's evidence rows (as store.evidence.rows returns them) and the set of
sources this conversation has read successfully. No database access here, so every verdict can be
tested with plain data and the tools can re-derive it before any write.
"""

from __future__ import annotations

from dataclasses import dataclass

from ... import policy_values

RESOLUTIONS = ("reship", "refund", "review")  # every outcome resolve_claim knows
CLAIMS_KEY = "delivery_claims_90d"            # where a result's detail carries the recent-claims count


def max_recent_claims() -> int:
    """K2/K4: more delivery claims than this in 90 days is high risk (support_agent/policy_values.toml)."""
    return policy_values.value("claims", "max_recent_claims")


@dataclass(frozen=True)
class ClaimDecision:
    stage: str                      # nothing_viewed | incomplete | complete
    outstanding: tuple[str, ...]    # sources that can be read now and have not been
    verdict: str | None             # complete only: supports | confirmed_delivered | conflict | high_risk | inconclusive
    allowed: tuple[str, ...]        # the outcomes allowed right now, from RESOLUTIONS
    rule_id: str                    # the rule that decides reship and refund at this stage
    explanation: str                # why, in words the agent can use

    def refusal_rule(self, resolution: str) -> str:
        """The rule behind refusing `resolution` (only meaningful when it is not in `allowed`)."""
        return "K5" if resolution == "review" else self.rule_id


def readable(rows: list[dict], viewed: set[str]) -> list[str]:
    """Sources that can be read now: every root, plus whatever a read result has led to."""
    known = {r["source"] for r in rows}
    led_to = {lead for r in rows if r["source"] in viewed for lead in r["leads"]}
    return [r["source"] for r in rows if r["root"] or r["source"] in led_to & known]


def evaluate(rows: list[dict], viewed: set[str]) -> ClaimDecision:
    """What the evidence read so far allows (K1-K5)."""
    seen = [r for r in rows if r["source"] in viewed]
    outstanding = tuple(src for src in readable(rows, viewed) if src not in viewed)
    if not seen:  # K1, and K5 needs at least one source read
        return ClaimDecision("nothing_viewed", outstanding, None, (), "K1",
                             "No evidence has been read yet; nothing can be offered before the evidence is reviewed.")
    if outstanding:  # K1; review by a person is already possible (K5)
        return ClaimDecision("incomplete", outstanding, None, ("review",), "K1",
                             "Review the remaining evidence first: " + ", ".join(outstanding) + ".")

    for_customer = any(r["supports"] == "customer" for r in seen)
    hard_for_store = any(r["supports"] == "store" and r["hard"] for r in seen)
    claims = max((int(r["detail"].get(CLAIMS_KEY, 0)) for r in seen), default=0)
    limit = max_recent_claims()

    if hard_for_store and not for_customer:  # K3
        return ClaimDecision("complete", (), "confirmed_delivered", ("review",), "K3",
                             "The evidence firmly confirms the delivery and nothing supports the claim, so no "
                             "reshipment or refund is possible.")
    if hard_for_store:  # K4: conclusive proof of delivery and evidence for the customer at once
        return ClaimDecision("complete", (), "conflict", ("review",), "K4",
                             "The evidence conflicts (some confirms the delivery, some supports the customer), "
                             "so a person has to review it.")
    if claims > limit:  # K4
        return ClaimDecision("complete", (), "high_risk", ("review",), "K4",
                             f"The account has {claims} delivery claims in the last 90 days, more than the "
                             f"{limit} allowed for an automatic outcome, so a person has to review it.")
    if for_customer:  # K2
        return ClaimDecision("complete", (), "supports", RESOLUTIONS, "K2",
                             "The evidence supports the customer: a reshipment or a refund is possible.")
    return ClaimDecision("complete", (), "inconclusive", ("review",), "K4",  # K4
                         "Nothing in the evidence is conclusive either way, so a person has to review it.")
