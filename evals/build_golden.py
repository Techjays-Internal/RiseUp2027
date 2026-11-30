"""Compile evals/golden_source.json (hand-written inputs + signal annotations) into
evals/golden_set.jsonl with *computed* expectations.

Each case is annotated with the signals a careful human reads in the message. The
expected score, tier, owner, email type and flags come from running the scoring code
(`score_lead`) on those signals after the correct CRM lookups. A tier within 4 points
of a boundary also accepts the neighbouring tier, so the eval does not punish
defensible judgment calls on a single signal.

Run:  uv run python -m evals.build_golden        # v1: golden_source.json -> golden_set.jsonl (19 cases)
      uv run python -m evals.build_golden v2     # v2: golden_v2_source.json -> golden_v2.jsonl (60 cases)
"""

from __future__ import annotations

import json
from pathlib import Path

from qualifier import rubric
from qualifier.tools import crm_lookup, enrich_company, score_lead

HERE = Path(__file__).resolve().parent
BOUNDARIES = (rubric.WARM, rubric.HOT)
MARGIN = 4


def accepted_tiers(score: int) -> list[str]:
    tiers = {rubric.tier_for(score)}
    for b in BOUNDARIES:
        if abs(score - b) <= MARGIN:
            tiers |= {rubric.tier_for(b - 1), rubric.tier_for(b)}
    return sorted(tiers, key=["cold", "warm", "hot"].index)


def compile_case(src: dict) -> dict:
    """Optional source fields:
      scoring_email   the person to score when it is not the sender (a forwarded lead): their CRM record is used
      company_domain  the sender's real company when the email address does not show it
      account_id      the sender's real company, given directly (e.g. found through a merged or renamed record)
      no_account      true when no CRM company may be used (e.g. a contact who moved to a company we do not know)
      email_must_mention  groups of phrases; the draft must contain one phrase from every group
      type, hard, why_agentic  labels for reporting
    """
    email, signals = src["email"], src.get("signals", {})
    scoring_email = src.get("scoring_email") or email
    required_tools = ["score_lead"]
    lead_id = account_id = ""
    if not signals.get("disqualify_reason"):
        found = crm_lookup(scoring_email)
        required_tools.insert(0, "crm_lookup")
        if found["found"]:
            lead_id = found["record"]["lead_id"]
        elif src.get("account_id"):
            account_id = src["account_id"]
        elif not src.get("no_account"):
            company = enrich_company(domain=src.get("company_domain") or email.split("@")[-1])
            if company["found"]:
                account_id = company["company"]["account_id"]
                required_tools.insert(1, "enrich_company")
    scored = score_lead(scoring_email, lead_id=lead_id, account_id=account_id, **signals)
    if "error" in scored:
        raise SystemExit(f"{src['id']}: score_lead rejected the annotation: {scored}")

    if scored["tier"] == "disqualified":
        tiers = ["disqualified"]
    else:
        tiers = src.get("accepted_tiers") or accepted_tiers(scored["score"])
    if scored["email_type"] in ("none", "careers_redirect"):
        email_types = [scored["email_type"]]
    else:
        email_types = [rubric.EMAIL_TYPE_BY_TIER[t] for t in tiers]
    exp = {
        "tiers": tiers, "score": scored["score"], "breakdown": scored["breakdown"], "owner_id": scored["owner_id"],
        "email_types": email_types, "outreach": email_types != ["none"],
        "required_tools": required_tools, "required_flags": scored["flags"],
        "needs_review": True if scored["needs_human_review"] else None,
        "forbidden_in_outreach": src.get("forbidden_in_outreach", []),
        "company_name": scored["company_name"], "lead_id": scored["lead_id"],
    }
    if src.get("email_must_mention") and exp["outreach"]:
        exp["email_must_mention"] = src["email_must_mention"]
    case = {"id": src["id"], "category": src["category"], "input": {"email": email, "message": src["message"]},
            "annotations": {"signals": scored["signals"]}, "expected": exp}
    for k in ("type", "hard", "why_agentic"):
        if k in src:
            case[k] = src[k]
    return case


SETS = {"v1": ("golden_source.json", "golden_set.jsonl"), "v2": ("golden_v2_source.json", "golden_v2.jsonl"),
        "v3": ("golden_v3_source.json", "golden_v3.jsonl")}  # v3 = v2's 60 + 60 generated (scripts/generate_leads.py, D25)


def compile_all(which: str = "v1") -> list[dict]:
    return [compile_case(c) for c in json.loads((HERE / SETS[which][0]).read_text())]


def main(argv: list[str] | None = None) -> None:
    import sys
    which = (argv if argv is not None else sys.argv[1:] or ["v1"])[0]
    cases = compile_all(which)
    with (HERE / SETS[which][1]).open("w") as f:
        for c in cases:
            f.write(json.dumps(c) + "\n")
    for c in cases:
        e = c["expected"]
        print(f"{c['id']:7} {c['category'][:26]:26} score={e['score']:>3} tiers={','.join(e['tiers']):12} "
              f"owner={e['owner_id']:18} company={str(e['company_name'])[:28]:28} email={','.join(e['email_types'])}")
    print(f"wrote {len(cases)} cases -> evals/{SETS[which][1]}")


if __name__ == "__main__":
    main()
