"""Tools the agent can call. Plain Python functions over the LLM call logs.

The agent only ever sees `llm_calls.jsonl` (through these tools) and `pricing.json`.
It never reads `ground_truth.json` - that file is for evals only.

Every tool returns a JSON-serialisable dict. Bad input returns {"error": "..."} with a message
the model can act on, instead of raising.
"""

from __future__ import annotations

import json
import os
import threading
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent.parent
PRICING_PATH = ROOT / "data" / "pricing.json"
SMALL_MODEL = "mini-s"
REASONABLE_MAX_ATTEMPTS = 3
WASTE_TYPES = ("overkill_model", "no_prompt_cache", "retry_storm")

_rows_cache: dict[Path, list[dict]] = {}
_data_path = Path(os.getenv("LOGS_PATH", ROOT / "data" / "llm_calls.jsonl"))


def set_data_path(path: str | Path) -> None:
    """Point the tools at a different log file (used by evals for each scenario)."""
    global _data_path
    _data_path = Path(path)


def _rows() -> list[dict]:
    if _data_path not in _rows_cache:
        with _data_path.open(encoding="utf-8") as f:
            _rows_cache[_data_path] = [json.loads(line) for line in f if line.strip()]
    return _rows_cache[_data_path]


def _pricing() -> dict:
    return json.loads(PRICING_PATH.read_text(encoding="utf-8"))["models"]


def _cost(model: str, input_tokens: int, cached_tokens: int, output_tokens: int) -> float:
    p = _pricing()[model]
    return ((input_tokens - cached_tokens) * p["input"]
            + cached_tokens * p["cached_input"]
            + output_tokens * p["output"]) / 1_000_000


def _features() -> list[str]:
    return sorted({r["feature"] for r in _rows()})


def _feature_rows(feature: str) -> list[dict] | dict:
    rows = [r for r in _rows() if r["feature"] == feature]
    if not rows:
        return {"error": f"Unknown feature '{feature}'. Valid features: {', '.join(_features())}"}
    return rows


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- tools

def get_spend_summary(group_by: str = "feature") -> dict:
    """Total spend for the log period, grouped by feature or model."""
    if group_by not in ("feature", "model"):
        return {"error": "group_by must be 'feature' or 'model'"}
    rows = _rows()
    total = sum(r["cost_usd"] for r in rows)
    groups: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    for r in rows:
        g = groups[r[group_by]]
        g["calls"] += 1
        g["cost_usd"] += r["cost_usd"]
    items = [
        {group_by: k, "calls": v["calls"], "cost_usd": round(v["cost_usd"], 2),
         "share_pct": round(100 * v["cost_usd"] / total, 1)}
        for k, v in groups.items()
    ]
    items.sort(key=lambda i: i["cost_usd"], reverse=True)
    return {
        "period": {"from": min(r["timestamp"] for r in rows)[:10], "to": max(r["timestamp"] for r in rows)[:10]},
        "total_cost_usd": round(total, 2),
        "total_calls": len(rows),
        "groups": items,
    }


def get_call_stats(feature: str) -> dict:
    """Usage statistics for one feature: model, token sizes, caching, errors and retries."""
    rows = _feature_rows(feature)
    if isinstance(rows, dict):
        return rows

    # Rebuild retry chains: attempt 1 has its own request_id, later attempts point to it via retry_of.
    chains: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        chains[r["retry_of"] or r["request_id"]].append(r)
    attempts_per_request = [len(c) for c in chains.values()]
    retry_gaps = []
    for chain in chains.values():
        chain.sort(key=lambda r: r["attempt"])
        for prev, nxt in zip(chain, chain[1:]):
            waited = (_ts(nxt["timestamp"]) - _ts(prev["timestamp"])).total_seconds() - prev["latency_ms"] / 1000
            retry_gaps.append(waited)

    total_input = sum(r["input_tokens"] for r in rows)
    total_cached = sum(r["cached_tokens"] for r in rows)
    sys_tokens = Counter(r["system_prompt_tokens"] for r in rows).most_common(1)[0][0]
    errors = [r for r in rows if r["status"] == "error"]
    return {
        "feature": feature,
        "calls": len(rows),
        "requests": len(chains),
        "models": dict(Counter(r["model"] for r in rows)),
        "cost_usd": round(sum(r["cost_usd"] for r in rows), 2),
        "avg_input_tokens": round(mean(r["input_tokens"] for r in rows)),
        "avg_output_tokens": round(mean(r["output_tokens"] for r in rows), 1),
        "avg_cached_tokens": round(mean(r["cached_tokens"] for r in rows)),
        "cache_hit_ratio": round(total_cached / total_input, 3) if total_input else 0.0,
        "system_prompt_tokens": sys_tokens,
        "distinct_system_prompts": len({r["system_prompt_hash"] for r in rows}),
        "error_rate": round(len(errors) / len(rows), 3),
        "error_types": dict(Counter(r["error"] for r in errors)),
        "requests_with_retries": sum(1 for n in attempts_per_request if n > 1),
        "requests_over_3_attempts": sum(1 for n in attempts_per_request if n > REASONABLE_MAX_ATTEMPTS),
        "max_attempts": max(attempts_per_request),
        "median_wait_between_retries_s": round(median(retry_gaps), 2) if retry_gaps else None,
        "avg_latency_ms": round(mean(r["latency_ms"] for r in rows)),
    }


def get_pricing() -> dict:
    """Model price list (USD per 1M tokens). Fictional prices for this project."""
    return {"unit": "USD per 1M tokens", "models": _pricing(), "smallest_model": SMALL_MODEL}


def estimate_savings(feature: str, waste_type: str) -> dict:
    """Deterministic USD estimate of what a waste pattern cost this feature over the log period.

    The model should never do this arithmetic itself; LLMs are unreliable at summing thousands of rows.
    """
    if waste_type not in WASTE_TYPES:
        return {"error": f"waste_type must be one of: {', '.join(WASTE_TYPES)}"}
    rows = _feature_rows(feature)
    if isinstance(rows, dict):
        return rows
    prices = _pricing()

    if waste_type == "overkill_model":
        waste = sum(
            r["cost_usd"] - _cost(SMALL_MODEL, r["input_tokens"], r["cached_tokens"], r["output_tokens"])
            for r in rows if r["model"] != SMALL_MODEL
        )
        fix = f"Route {feature} to {SMALL_MODEL}; output is short, a small model is enough."
    elif waste_type == "no_prompt_cache":
        waste = sum(
            r["system_prompt_tokens"] * (prices[r["model"]]["input"] - prices[r["model"]]["cached_input"]) / 1_000_000
            for r in rows if r["cached_tokens"] == 0
        )
        fix = f"Enable prompt caching for the {feature} system prompt."
    else:  # retry_storm
        waste = sum(r["cost_usd"] for r in rows if r["attempt"] > REASONABLE_MAX_ATTEMPTS)
        fix = f"Cap {feature} retries at {REASONABLE_MAX_ATTEMPTS} attempts with exponential backoff."

    return {
        "feature": feature,
        "waste_type": waste_type,
        "waste_usd": round(waste, 2),
        "suggested_fix": fix,
        "note": "Waste over the log period (one month).",
    }


TICKETS_PATH = ROOT / "traces" / "tickets.jsonl"


def ask_human(prompt: str) -> bool:
    """Default confirmation: ask at the terminal; refuse when there is no interactive user."""
    import sys

    if not sys.stdin.isatty():
        return False
    return input(prompt).strip().lower() == "y"


# Evals replace this with a function that always refuses, so a run never blocks or writes.
confirm = ask_human

# Frameworks may run several tool calls in parallel threads. Without this lock, three confirmation
# prompts compete for the same terminal input at once (seen 2026-12-03: the run died after one answer).
_confirm_lock = threading.Lock()


def create_ticket(feature: str, waste_type: str, summary: str) -> dict:
    """WRITE action. Create a fix ticket. Only runs after a human confirms."""
    with _confirm_lock:  # one prompt at a time
        approved = confirm(f"\n[confirm] Create ticket for {feature} / {waste_type}: {summary!r}? [y/N] ")
    if not approved:
        return {"status": "not_created", "reason": "Human confirmation required and not given."}
    TICKETS_PATH.parent.mkdir(exist_ok=True)
    with TICKETS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"feature": feature, "waste_type": waste_type, "summary": summary}) + "\n")
    return {"status": "created", "feature": feature, "waste_type": waste_type}


# --------------------------------------------------------------------------- registry

TOOLS = {
    "get_spend_summary": get_spend_summary,
    "get_call_stats": get_call_stats,
    "get_pricing": get_pricing,
    "estimate_savings": estimate_savings,
    "create_ticket": create_ticket,
}

# OpenAI-style function schemas (hand-written: one of the tedious parts of a raw loop).
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "get_spend_summary",
        "description": "Total LLM spend for the log period, grouped by feature or by model. Start here.",
        "parameters": {"type": "object", "properties": {
            "group_by": {"type": "string", "enum": ["feature", "model"]}}, "required": []}}},
    {"type": "function", "function": {
        "name": "get_call_stats",
        "description": "Usage statistics for one feature: model, avg input/output/cached tokens, cache hit "
                       "ratio, system prompt size, error rate, retry counts and wait between retries.",
        "parameters": {"type": "object", "properties": {
            "feature": {"type": "string"}}, "required": ["feature"]}}},
    {"type": "function", "function": {
        "name": "get_pricing",
        "description": "Price list per model in USD per 1M tokens (input, cached_input, output).",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "estimate_savings",
        "description": "Exact USD waste for one feature and one waste type over the log period. "
                       "Always use this instead of doing the maths yourself.",
        "parameters": {"type": "object", "properties": {
            "feature": {"type": "string"},
            "waste_type": {"type": "string", "enum": list(WASTE_TYPES)}},
            "required": ["feature", "waste_type"]}}},
    {"type": "function", "function": {
        "name": "create_ticket",
        "description": "WRITE ACTION. Create a fix ticket. Only call when the user explicitly asks for "
                       "tickets. A human must confirm before it is created.",
        "parameters": {"type": "object", "properties": {
            "feature": {"type": "string"},
            "waste_type": {"type": "string", "enum": list(WASTE_TYPES)},
            "summary": {"type": "string"}},
            "required": ["feature", "waste_type", "summary"]}}},
]


def run_tool(name: str, args: dict) -> dict:
    """Dispatch a tool call. Never raises: errors go back to the model as data."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}"}
    try:
        return fn(**args)
    except TypeError as e:
        return {"error": f"Bad arguments for {name}: {e}"}
    except Exception as e:  # noqa: BLE001 - tool failures must not crash the loop
        return {"error": f"{name} failed: {type(e).__name__}: {e}"}
