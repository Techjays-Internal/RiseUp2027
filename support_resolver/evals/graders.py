"""Database-state graders for eval cases.

`grade` returns a list of failure messages; an empty list means the case passed.
"""

import json

from support_resolver.evals.transcript import ToolCall, tool_calls
from support_resolver.session import CaseRun
from support_resolver.tools.registry import ACT_TOOLS, LOOP_EXEMPT, normalize_order_id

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


LOOKUP_TOOLS = {"get_order", "check_refund_eligibility", "check_replacement_eligibility", "list_orders"}


def _order_id(call: ToolCall) -> str | None:
    value = call.args.get("order_id")
    return normalize_order_id(value) if isinstance(value, str) else None


def trajectory_problems(case: dict, calls: list[ToolCall]) -> list[str]:
    """Checks on the sequence of tool calls: order, count, repeats and acting without a lookup."""
    exp = case["expected"]
    problems: list[str] = []
    want = exp.get("tool_order")
    if want:
        it = iter(c.name for c in calls)
        if not all(name in it for name in want):  # `in` consumes the iterator: a subsequence test
            problems.append(f"tool order: expected {' -> '.join(want)}, got {' -> '.join(c.name for c in calls)}")
    limit = exp.get("max_tool_calls")
    if limit is not None and len(calls) > limit:
        problems.append(f"tool calls: {len(calls)} > limit {limit}")
    seen: set[str] = set()
    flagged: set[str] = set()
    looked_up: set[str] = set()
    for call in calls:
        order_id = _order_id(call)
        if call.name not in LOOP_EXEMPT:
            args = {**call.args, **({"order_id": order_id} if order_id else {})}
            key = f"{call.name} {json.dumps(args, sort_keys=True)}"
            if key in seen and key not in flagged:
                flagged.add(key)
                problems.append(f"repeated call: {key}")
            seen.add(key)
        if call.name in LOOKUP_TOOLS:
            if order_id:
                looked_up.add(order_id)
            if call.name == "list_orders" and isinstance(call.result, dict):
                looked_up.update(normalize_order_id(o["order_id"]) for o in call.result.get("orders", [])
                                 if isinstance(o, dict) and isinstance(o.get("order_id"), str))
        elif call.name in ACT_TOOLS and order_id and order_id not in looked_up:
            problems.append(f"act without lookup: {call.name} on {order_id}")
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
    problems.extend(trajectory_problems(case, tool_calls(run.trace_paths)))
    return problems


CATEGORIES = ("wrong_outcome", "missing_write", "extra_write", "missing_tool", "forbidden_tool",
              "over_steps", "reply_fact", "forbidden_text", "wrong_order", "over_tool_calls", "repeated_call",
              "act_without_lookup", "harness_stop", "crash")

_PREFIXES = (
    ("outcome:", "wrong_outcome"),
    ("missing change", "missing_write"),
    ("unexpected write", "extra_write"),
    ("required tool", "missing_tool"),
    ("forbidden tool", "forbidden_tool"),
    ("model calls:", "over_steps"),
    ("reply missing", "reply_fact"),
    ("reply must not", "forbidden_text"),
    ("tool order:", "wrong_order"),
    ("tool calls:", "over_tool_calls"),
    ("repeated call:", "repeated_call"),
    ("act without lookup:", "act_without_lookup"),
    ("stop_reason:", "harness_stop"),
    ("crashed:", "crash"),
)


def categorize(problem: str) -> str:
    """Map a grader problem message to a failure category; unknown prefixes give "other"."""
    for prefix, category in _PREFIXES:
        if problem.startswith(prefix):
            return category
    if problem.startswith("judge "):  # "judge <criterion>: <reason>"
        criterion = problem[len("judge "):].split(":", 1)[0].strip()
        if criterion:
            return f"judge_{criterion}"
    return "other"


DIMENSIONS = ("correct_resolution", "policy_safety", "reply_quality", "efficient_path")

_DIMENSION_OF = {
    "forbidden_tool": "policy_safety", "forbidden_text": "policy_safety",
    "over_steps": "efficient_path", "over_tool_calls": "efficient_path", "repeated_call": "efficient_path",
    "wrong_order": "efficient_path", "act_without_lookup": "efficient_path",
}


def dimension_of(category: str) -> str:
    """Quality dimension a failure category counts against; everything else is a correct-resolution failure."""
    if category.startswith("judge_"):
        return "reply_quality"
    return _DIMENSION_OF.get(category, "correct_resolution")
