"""The scoring code: points, tiers and email types for a lead (DECISIONS.md D12-D14).

Plain arithmetic, no LLM. The agent extracts signals from the message and calls the
`score_lead` tool (qualifier/tools.py), which looks the lead up in the CRM and calls
`score()` here. The same code computes the golden-set expectations (evals/build_golden.py)
and the back-test (evals/backtest_rubric.py).

Keep the numbers here and in skills/lead-qualification/SKILL.md in sync.
"""

from __future__ import annotations

import math
from typing import Any

# --- Message side (the agent extracts these signals) ---
INTENT_PTS = {"pain": 10, "timeline": 8, "budget": 7, "asks_for_call": 5}  # max 30
SERVICE_FIT_PTS = {"strong": 25, "partial": 12, "none": 0}  # max 25

# --- CRM side (looked up by code, never passed in by the agent) ---
CLIENT_PTS, REFERRAL_PTS, OPEN_OPP_PTS, ENGAGED_PTS = 8, 4, 4, 4  # relationship, max 20
SENIORITY_PTS = {"c_suite": 8, "vp": 8, "director": 6, "manager": 4, "individual_contributor": 1}
BUYER_ROLE_PTS = {"economic_buyer": 7, "champion": 5, "technical_evaluator": 3, "end_user": 1}  # authority, max 15
EMPLOYEE_PTS = {"<200": 1, "200-499": 3, "500-999": 4, "1000-1999": 5, "2000+": 5}
REVENUE_PTS = {"<$1M": 0, "$1M-$10M": 2, "$10M-$50M": 3, "$50M-$200M": 4, "$200M+": 5}  # ability to pay, max 10

HOT, WARM = 65, 40
EMAIL_TYPE_BY_TIER = {"hot": "discovery_call", "warm": "qualifying_questions", "cold": "polite_reply"}
DISQUALIFY_REASONS = {"student", "job_seeker", "vendor", "competitor", "spam"}
FREE_MAIL_DOMAINS = {"gmail.com", "outlook.com", "yahoo.com", "hotmail.com", "icloud.com"}  # sender's company unknown from the address
CAREERS_REASONS = {"student", "job_seeker"}  # these get a pointer to the careers page, not silence

EMAIL_GUIDANCE = {
    "discovery_call": "Personal reply from the assigned rep, under 120 words. Use the lead's own words for the "
                      "problem and propose a 30-minute discovery call with two or three time options.",
    "qualifying_questions": "Under 120 words. Thank them, restate the need, ask two or three questions about "
                            "scope, budget and timeline, and offer a short call.",
    "polite_reply": "Under 80 words. Polite and low-pressure: ask what they need help with, or point to one "
                    "relevant piece of past work. No hard sell.",
    "careers_redirect": "Under 60 words. Kind reply pointing them to the careers page. No sales content.",
    "none": "Do not draft an email.",
}


def _num(v: Any) -> float:
    try:
        f = float(v)
        return 0.0 if math.isnan(f) else f
    except (TypeError, ValueError):
        return 0.0


def _bool(v: Any) -> bool:
    return str(v).strip().lower() in {"true", "1", "yes"}


def intent(signals: dict | None) -> int:
    signals = signals or {}
    return min(30, sum(p for k, p in INTENT_PTS.items() if signals.get(k)))


def service_fit(signals: dict | None) -> int:
    return SERVICE_FIT_PTS.get(str((signals or {}).get("service_fit") or "none").lower(), 0)


def relationship(contact: dict | None, won_deals: int = 0) -> int:
    """Existing client (account level) plus source, open opportunity and engagement (contact level)."""
    pts = CLIENT_PTS if won_deals > 0 else 0
    c = contact or {}
    if c.get("lead_source") == "partner_referral":
        pts += REFERRAL_PTS
    if _bool(c.get("has_open_opportunity")):
        pts += OPEN_OPP_PTS
    if _num(c.get("inbound_touch_count")) >= 3 or _num(c.get("pricing_page_views")) >= 1 or _num(c.get("demo_page_views")) >= 1:
        pts += ENGAGED_PTS
    return min(20, pts)


def authority(contact: dict | None, stated_seniority: str = "") -> int:
    """From the CRM when the contact is known; otherwise seniority only, from an explicit title in the message."""
    if contact:
        return min(15, SENIORITY_PTS.get(contact.get("seniority", ""), 0) + BUYER_ROLE_PTS.get(contact.get("buyer_role", ""), 0))
    return SENIORITY_PTS.get(stated_seniority or "", 0)


def ability_to_pay(firmo: dict | None) -> int:
    f = firmo or {}
    return min(10, EMPLOYEE_PTS.get(f.get("employee_band", ""), 0) + REVENUE_PTS.get(f.get("estimated_revenue_band", ""), 0))


def tier_for(score: int) -> str:
    return "hot" if score >= HOT else "warm" if score >= WARM else "cold"


def score(contact: dict | None, firmo: dict | None, won_deals: int, signals: dict | None) -> dict:
    """contact: CRM contact record or None. firmo: the record carrying employee and revenue bands
    (the contact record, or the account when only the company is known)."""
    signals = signals or {}
    parts = {
        "intent": intent(signals),
        "service_fit": service_fit(signals),
        "relationship": relationship(contact, won_deals),
        "authority": authority(contact, signals.get("stated_seniority") or ""),
        "ability_to_pay": ability_to_pay(firmo),
    }
    total = sum(parts.values())
    return {"score": total, "breakdown": parts, "tier": tier_for(total)}
