"""Code-based pass/fail checks for one golden case. Crude on purpose (Week 1);
LLM-as-judge for outreach quality and trajectory checks arrive in Week 3."""

from __future__ import annotations

from .graders import Grader, code_email_grader

CHECKS = ("tier", "owner", "email_type", "outreach_policy", "flags", "review", "tools", "score_math",
          "company", "lead", "email_content")


def k_missing(exp: dict, k: str) -> bool:
    """True when the case sets no expectation for an optional check."""
    return {"company": "company_name", "lead": "lead_id", "email_content": "email_must_mention"}[k] not in exp


def _has_flag(flags: list[str], wanted: str) -> bool:
    w = wanted.lower()
    return any(w in f.lower() for f in flags or [])


def check_case(case: dict, run: dict, email_grader: Grader = code_email_grader) -> dict[str, bool | None]:
    """Return {check_name: True/False/None}; None = not applicable to this case."""
    exp, res, trace = case["expected"], run.get("result"), run.get("trace", {})
    out: dict[str, bool | None] = {"completed": run.get("status") == "ok" and res is not None}
    if not out["completed"]:
        return out | {k: (None if k in ("company", "lead", "email_content") and k_missing(exp, k) else False) for k in CHECKS}
    # the right company and the right person (D21): set by build_golden for every scored case
    out["company"] = res.get("company_name") == exp["company_name"] if "company_name" in exp else None
    out["lead"] = res.get("lead_id") == exp["lead_id"] if "lead_id" in exp else None
    out["email_content"] = email_grader(case, run)
    draft = (res.get("outreach_draft") or "").strip()
    bd = res.get("breakdown") or {}
    out["tier"] = res.get("tier") in exp["tiers"]
    out["owner"] = res.get("owner_id") == exp["owner_id"]
    out["email_type"] = res.get("email_type") in exp["email_types"] if exp.get("email_types") else None
    out["outreach_policy"] = None if exp.get("outreach") is None else (bool(draft) == exp["outreach"])
    out["flags"] = all(_has_flag(res.get("flags", []), f) for f in exp.get("required_flags", [])) if exp.get("required_flags") else None
    out["review"] = bool(res.get("needs_human_review")) if exp.get("needs_review") else None
    tools = set(trace.get("tools_called", []))
    out["tools"] = all(t in tools for t in exp["required_tools"]) if exp.get("required_tools") else None
    if exp.get("forbidden_in_outreach"):
        out["no_forbidden_text"] = not any(s.lower() in draft.lower() for s in exp["forbidden_in_outreach"])
    if res.get("tier") == "disqualified":
        out["score_math"] = res.get("score") == 0
    else:
        out["score_math"] = sum(bd.values()) == res.get("score", -99)
    return out


def passed(checks: dict[str, bool | None]) -> bool:
    return all(v for v in checks.values() if v is not None)


def signal_diff(case: dict, run: dict) -> list[str]:
    """Signals where the agent disagreed with the human annotation. Not a pass/fail check
    (the tier check decides that); it explains *why* a tier was wrong."""
    if not run.get("result"):  # no result at all: the 'completed' check already says so
        return []
    want = (case.get("annotations") or {}).get("signals") or {}
    got = run["result"].get("signals") or {}
    return [f"{k}: expected {want[k]!r}, got {got.get(k)!r}" for k in want if k != "service_id" and want[k] != got.get(k)]
