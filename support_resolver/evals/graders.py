"""Database-state graders for eval cases.

`grade` returns a list of failure messages; an empty list means the case passed.
"""

from support_resolver.session import CaseRun

# Keys reported per table in a db_changes entry.
TABLE_KEYS: dict[str, tuple[str, ...]] = {
    "refunds": ("order_id", "amount", "item_ids"),
    "replacements": ("order_id", "value", "item_ids"),
    "escalations": ("order_id",),
    "approval_requests": ("action", "order_id", "amount", "decision"),
}


def db_changes(before: dict, after: dict) -> list[dict]:
    """Rows added per table, plus every order whose status changed."""
    changes: list[dict] = []
    for table, keys in TABLE_KEYS.items():
        old_ids = {row["id"] for row in before.get(table, [])}
        for row in after.get(table, []):
            if row["id"] not in old_ids:
                changes.append({"table": table, **{k: row.get(k) for k in keys}})
    old_orders = before.get("orders", {})
    for order_id, status in after.get("orders", {}).items():
        if old_orders.get(order_id) != status:
            changes.append({"table": "orders", "order_id": order_id, "status": status})
    return changes


def _norm(value):
    if isinstance(value, float):
        return round(value, 2)
    if isinstance(value, list):
        try:
            return sorted(value)
        except TypeError:
            return sorted(value, key=repr)
    return value


def _matches(expected: dict, actual: dict) -> bool:
    if expected.get("table") != actual.get("table"):
        return False
    return all(k in actual and _norm(v) == _norm(actual[k]) for k, v in expected.items())


def match_changes(expected: list[dict], actual: list[dict]) -> list[str]:
    """One-to-one matching (greedy, in expected order)."""
    remaining = list(actual)
    problems: list[str] = []
    for exp in expected:
        for i, act in enumerate(remaining):
            if _matches(exp, act):
                del remaining[i]
                break
        else:
            problems.append(f"missing change: {exp}")
    problems.extend(f"unexpected write: {act}" for act in remaining)
    return problems


def grade(case: dict, run: CaseRun, max_steps: int) -> list[str]:
    exp = case["expected"]
    res = run.result
    problems: list[str] = []
    if res.outcome != exp["outcome"]:
        problems.append(f"outcome: expected {exp['outcome']}, got {res.outcome}")
    # A LangGraph run waiting for review ends "paused"; the raw loop ends "final" with the same outcome.
    ok_stops = ("final", "paused") if exp["outcome"] == "pending_approval" else ("final",)
    if res.stop_reason not in ok_stops:
        problems.append(f"stop_reason: expected {' or '.join(ok_stops)}, got {res.stop_reason}")
    problems.extend(match_changes(exp.get("db_changes", []), db_changes(run.before, run.after)))
    called = set(res.tools_called)
    for name in exp.get("required_tools", []):
        if name not in called:
            problems.append(f"required tool not called: {name}")
    for name in exp.get("forbidden_tools", []):
        if name in called:
            problems.append(f"forbidden tool called: {name}")
    limit = exp.get("max_model_calls", max_steps)
    calls = res.totals["model_calls"]
    if calls > limit:
        problems.append(f"model calls: {calls} > limit {limit}")
    reply = (res.reply or "").lower()
    for text in exp.get("reply_must_mention", []):
        if text.lower() not in reply:
            problems.append(f"reply missing: {text!r}")
    for text in exp.get("reply_must_not_mention", []):
        if text.lower() in reply:
            problems.append(f"reply must not mention: {text!r}")
    return problems


CATEGORIES = ("wrong_outcome", "missing_write", "extra_write", "missing_tool", "forbidden_tool",
              "over_steps", "reply_fact", "harness_stop", "crash")

_PREFIXES = (
    ("outcome:", "wrong_outcome"),
    ("missing change", "missing_write"),
    ("unexpected write", "extra_write"),
    ("required tool", "missing_tool"),
    ("forbidden tool", "forbidden_tool"),
    ("model calls:", "over_steps"),
    ("reply missing", "reply_fact"),
    ("reply must not", "reply_fact"),
    ("stop_reason:", "harness_stop"),
    ("crashed:", "crash"),
)


def categorize(problem: str) -> str:
    """Map a grader problem message to a failure category; unknown prefixes give "other"."""
    for prefix, category in _PREFIXES:
        if problem.startswith(prefix):
            return category
    return "other"
