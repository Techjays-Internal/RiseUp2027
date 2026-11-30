"""Code-based graders for one run. No LLM judge yet (that is Week 3).

A run PASSES when the agent submitted a report, named the right root-cause category and
service, and every evidence quote can be found in what its tools actually returned
(so it cannot pass by inventing log lines). The other checks are reported, not gated.
"""
from __future__ import annotations

import re


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", str(text)).strip().strip("\"'`").lower()


def squash(text: str) -> str:
    """For keyword checks: 'Roll back' and 'roll-back' both match 'rollback'."""
    return re.sub(r"[\s\-_]+", "", norm(text))


def quote_found(quote: str, haystack: str) -> bool:
    """True if the quote (or every chunk of it around '...') appears in the tool output."""
    parts = [p.strip() for p in re.split(r"\.\.\.|…", norm(quote)) if len(p.strip()) >= 6]
    return bool(parts) and all(p in haystack for p in parts)


def grade(expected: dict, result: dict, events: list[dict]) -> dict:
    report = result.get("report") or {}
    tool_output = norm(" \n ".join(e["result"] for e in events if e["type"] == "tool_call"))
    tools_used = {e["name"] for e in events if e["type"] == "tool_call"}
    evidence = report.get("evidence") or []
    grounded = [quote_found(q, tool_output) for q in evidence]
    answer_text = norm(" ".join([report.get("summary", ""), *map(str, evidence)]))
    service = norm(report.get("affected_service", ""))

    checks = {
        "submitted": result.get("status") == "submitted",
        "category_correct": report.get("root_cause_category") == expected["category"],
        "service_correct": bool(service) and any(s in service for s in map(norm, expected["services"])),
        "evidence_grounded": bool(evidence) and all(grounded),
        # Reported only:
        "key_evidence_cited": any(norm(k) in answer_text for k in expected["key_evidence"]),
        "fix_mentions_keyword": any(squash(k) in squash(report.get("suggested_fix", "")) for k in expected["fix_keywords"]),
        "required_tools_used": set(expected["required_tools"]) <= tools_used,
    }
    checks["pass"] = all(checks[k] for k in ("submitted", "category_correct", "service_correct", "evidence_grounded"))
    checks["ungrounded_quotes"] = [q for q, ok in zip(evidence, grounded) if not ok]
    return checks
