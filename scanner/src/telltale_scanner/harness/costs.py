"""Cost and latency of one run of Telltale's own agent (H03-T05).

From the run's ``LLMRunner`` call records (every attempt, repairs included) and the guard's
per-node wall times: wall time, LLM calls, tokens and cost, by node (discover, name, plan,
patch, verify, ...) and by model. The same numbers are in the self-trace (``SelfWatch``):
``tests`` check the two agree.
"""

from __future__ import annotations

from typing import Any

NODE_GROUPS = ("snapshot", "discover", "name", "plan", "patch", "verify", "write")


def node_group(node: str | None) -> str:
    if not node:
        return "other"
    if node.startswith("discover") or node == "aggregate":
        return "discover"
    return node


def _bucket() -> dict[str, Any]:
    return {"calls": 0, "tokens_in": 0, "tokens_out": 0, "cost_usd": 0.0, "llm_ms": 0.0}


def cost_breakdown(runner: Any, guard: Any = None, wall_s: float | None = None) -> dict[str, Any]:
    by_node: dict[str, dict[str, Any]] = {}
    by_model: dict[str, dict[str, Any]] = {}
    calls = list(getattr(runner, "calls", []) or [])
    for c in calls:
        for key, table in ((node_group(c.node), by_node), (c.model or "none", by_model)):
            b = table.setdefault(key, _bucket())
            b["calls"] += 1
            b["tokens_in"] += c.tokens_in
            b["tokens_out"] += c.tokens_out
            b["cost_usd"] += c.cost_usd
            b["llm_ms"] += c.latency_ms
    if guard is not None:
        for node, ms in guard.node_ms.items():
            b = by_node.setdefault(node_group(node), _bucket())
            b["wall_ms"] = round(b.get("wall_ms", 0.0) + ms, 1)
    for table in (by_node, by_model):
        for b in table.values():
            b["cost_usd"] = round(b["cost_usd"], 6)
            b["llm_ms"] = round(b["llm_ms"], 1)
    return {
        "wall_s": round(wall_s, 3) if wall_s is not None else None,
        "llm_calls": len(calls),
        "failed_calls": sum(1 for c in calls if not c.ok),
        "retries": sum(c.retries for c in calls),
        "repairs": sum(1 for c in calls if c.repair),
        "tokens_in": sum(c.tokens_in for c in calls),
        "tokens_out": sum(c.tokens_out for c in calls),
        "cost_usd": round(sum(c.cost_usd for c in calls), 6),
        "by_node": dict(sorted(by_node.items())),
        "by_model": dict(sorted(by_model.items())),
    }
