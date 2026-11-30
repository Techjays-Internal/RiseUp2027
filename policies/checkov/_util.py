"""Helpers shared by the BOS checks. Checkov hands a check HCL values wrapped in one-item lists and plan values raw;
these helpers accept both."""

from __future__ import annotations

import json
from typing import Any


def unwrap(value: Any) -> Any:
    """[x] -> x, repeatedly; anything else unchanged."""
    while isinstance(value, list) and len(value) == 1:
        value = value[0]
    return value


def as_list(value: Any) -> list[Any]:
    value = unwrap(value)
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def as_int(value: Any) -> int | None:
    value = unwrap(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def policy_statements(policy: Any) -> list[dict[str, Any]] | None:
    """Statements of an IAM policy given as a JSON string or a dict. None when it cannot be read (unknown at plan)."""
    policy = unwrap(policy)
    if isinstance(policy, str):
        try:
            policy = json.loads(policy)
        except ValueError:
            return None
    if not isinstance(policy, dict):
        return None
    statements = policy.get("Statement", [])
    return statements if isinstance(statements, list) else [statements]
