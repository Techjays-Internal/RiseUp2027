"""Deterministic eligibility engine. No LLM involved."""

from typing import Literal

from pydantic import BaseModel, Field

from .state import Profile, Rule, Scheme

Outcome = Literal["pass", "fail", "unknown"]
Status = Literal["eligible", "maybe", "not_eligible"]
_ORDER = {"eligible": 0, "maybe": 1, "not_eligible": 2}


class MatchResult(BaseModel):
    scheme_id: str
    status: Status
    passed: list[str] = Field(default_factory=list)
    failed: list[str] = Field(default_factory=list)
    unknown_fields: list[str] = Field(default_factory=list)


def evaluate_rule(rule: Rule, profile: Profile) -> Outcome:
    actual = getattr(profile, rule.field, None)
    if actual is None:
        return "unknown"
    op, v = rule.op, rule.value
    if op == "eq":
        ok = actual == v
    elif op == "in":
        ok = actual in v
    elif op == "lte":
        ok = actual <= v
    elif op == "gte":
        ok = actual >= v
    elif op == "between":
        ok = v[0] <= actual <= v[1]
    elif op == "is_true":
        ok = bool(actual) is True
    else:  # pragma: no cover - Literal type prevents this
        raise ValueError(f"unknown op {op}")
    return "pass" if ok else "fail"


def _evaluate_group(group: list[Rule], profile: Profile) -> tuple[Outcome, list[str], list[str], list[str]]:
    """OR-group: pass if any passes; fail only if all fail; else unknown."""
    passed, failed, unknown = [], [], []
    for rule in group:
        out = evaluate_rule(rule, profile)
        (passed if out == "pass" else failed if out == "fail" else unknown).append(rule.field)
    if passed:
        return "pass", passed, [], []
    if unknown:
        return "unknown", [], [], unknown
    return "fail", [], failed, []


def evaluate_scheme(scheme: Scheme, profile: Profile) -> MatchResult:
    passed, failed, unknown = [], [], []
    for rule in scheme.eligibility:
        out = evaluate_rule(rule, profile)
        (passed if out == "pass" else failed if out == "fail" else unknown).append(rule.field)
    for group in scheme.any_of:
        _, p, f, u = _evaluate_group(group, profile)
        passed += p
        failed += f
        unknown += u
    status: Status = "not_eligible" if failed else "maybe" if unknown else "eligible"
    return MatchResult(scheme_id=scheme.id, status=status, passed=passed, failed=failed, unknown_fields=unknown)


def match_all(schemes: list[Scheme], profile: Profile) -> list[MatchResult]:
    results = [evaluate_scheme(s, profile) for s in schemes]
    return sorted(results, key=lambda r: _ORDER[r.status])
