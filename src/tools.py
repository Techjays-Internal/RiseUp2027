"""Tools the agent can call. Plain Python functions over the LLM call logs.

The agent only ever sees `llm_calls.jsonl` (through these tools) and `pricing.json`.
It never reads `ground_truth.json` - that file is for evals only.

Every tool returns a JSON-serialisable dict. Bad input returns {"error": "..."} with a message
the model can act on, instead of raising.

Data loading is tolerant (Week 2): rows that are not valid JSON or miss a required field are skipped
and counted, not fatal. A missing or empty log file raises DataUnavailable with a message for a human.
"""

from __future__ import annotations

import json
import os
import threading
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parent.parent
PRICING_PATH = ROOT / "data" / "pricing.json"
SMALL_MODEL = "mini-s"
REASONABLE_MAX_ATTEMPTS = 3
WASTE_TYPES = ("overkill_model", "no_prompt_cache", "retry_storm", "context_bloat", "duplicate_calls")
KEEP_TURNS = 2  # context_bloat fix: send only the last 2 turns of a conversation
SUMMARY_TOP_N = 15     # get_spend_summary lists this many groups; the rest are rolled up (Week 2 Wed)
SCAN_MAX_ROWS = 200    # scan_features never returns more rows than this

# Field -> accepted types. A row missing any of these (or with the wrong type) is skipped.
REQUIRED_FIELDS: dict[str, tuple[type, ...]] = {
    "timestamp": (str,), "request_id": (str,), "feature": (str,), "model": (str,),
    "input_tokens": (int,), "cached_tokens": (int,), "output_tokens": (int,),
    "system_prompt_tokens": (int,), "system_prompt_hash": (str,), "status": (str,),
    "attempt": (int,), "latency_ms": (int, float), "cost_usd": (int, float),
}
NULLABLE_FIELDS = ("error", "retry_of")


class DataUnavailable(Exception):
    """The log file cannot be audited at all (missing, empty, or no usable rows)."""


_rows_cache: dict[Path, list[dict]] = {}
_load_report: dict[Path, dict] = {}
_data_path = Path(os.getenv("LOGS_PATH", ROOT / "data" / "llm_calls.jsonl"))


def set_data_path(path: str | Path) -> None:
    """Point the tools at a different log file (used by evals for each scenario)."""
    global _data_path
    _data_path = Path(path)


def _row_problem(row: object) -> str | None:
    """Why a parsed row cannot be used, or None if it is fine."""
    if not isinstance(row, dict):
        return "not a JSON object"
    for field, types in REQUIRED_FIELDS.items():
        if field not in row:
            return f"missing field '{field}'"
        value = row[field]
        if isinstance(value, bool) or not isinstance(value, types):
            return f"bad type for '{field}'"
    for field in NULLABLE_FIELDS:
        if field not in row:
            return f"missing field '{field}'"
    if row["model"] not in _pricing():
        return f"model '{row['model']}' not in pricing.json"
    return None


def _load(path: Path) -> tuple[list[dict], dict]:
    if not path.exists():
        raise DataUnavailable(f"Log file not found: {path}. Generate it with `python data/generate.py` "
                              "or pass --data <path to llm_calls.jsonl>.")
    rows: list[dict] = []
    reasons: Counter = Counter()
    examples: list[str] = []
    with path.open(encoding="utf-8", errors="replace") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                problem = _row_problem(row)
            except json.JSONDecodeError:
                problem = "invalid JSON"
            if problem is None:
                rows.append(row)
                continue
            reasons[problem] += 1
            if len(examples) < 3:
                examples.append(f"line {line_no}: {problem}")
    report = {"rows_loaded": len(rows), "rows_skipped": sum(reasons.values()),
              "skip_reasons": dict(reasons), "examples": examples}
    if not rows:
        detail = f" ({report['rows_skipped']} rows skipped, e.g. {'; '.join(examples)})" if reasons else ""
        raise DataUnavailable(f"Log file has no usable rows: {path}{detail}. Nothing to audit.")
    return rows, report


def _rows() -> list[dict]:
    if _data_path not in _rows_cache:
        _rows_cache[_data_path], _load_report[_data_path] = _load(_data_path)
    return _rows_cache[_data_path]


def data_status() -> dict:
    """Pre-flight check before spending model tokens: {"ok": True, **load report} or {"ok": False, "error"}."""
    try:
        _rows()
    except DataUnavailable as e:
        return {"ok": False, "error": str(e)}
    return {"ok": True, **_load_report[_data_path]}


def _data_quality() -> dict | None:
    report = _load_report.get(_data_path)
    if not report or not report["rows_skipped"]:
        return None
    return {**report, "note": "Some log rows were unreadable and skipped. Mention this in the summary; "
                              "dollar figures cover the loaded rows only."}


@lru_cache(maxsize=1)  # Week 2 Mon: re-reading this file for every row made estimate_savings take ~1 s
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
    wanted = feature.strip().lower() if isinstance(feature, str) else ""  # tolerate "Chatbot " etc.
    rows = [r for r in _rows() if r["feature"].lower() == wanted]
    if not rows:
        return {"error": f"Unknown feature '{feature}'. Valid features: {', '.join(_features())}"}
    return rows


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- tools

def get_spend_summary(group_by: str = "feature", top_n: int = SUMMARY_TOP_N) -> dict:
    """Total spend for the log period, grouped by feature or model.

    Lists the top_n groups by cost; the rest are rolled up into `other` (count, cost, names).
    """
    if group_by not in ("feature", "model"):
        return {"error": "group_by must be 'feature' or 'model'"}
    if not isinstance(top_n, int) or top_n < 1:
        return {"error": "top_n must be a positive integer"}
    rows = _rows()
    total = sum(r["cost_usd"] for r in rows)
    groups: dict[str, dict] = defaultdict(lambda: {"calls": 0, "cost_usd": 0.0})
    for r in rows:
        g = groups[r[group_by]]
        g["calls"] += 1
        g["cost_usd"] += r["cost_usd"]
    items = [
        {group_by: k, "calls": v["calls"], "cost_usd": round(v["cost_usd"], 2),
         "share_pct": round(100 * v["cost_usd"] / total, 1) if total else 0.0}
        for k, v in groups.items()
    ]
    items.sort(key=lambda i: i["cost_usd"], reverse=True)
    out = {
        "period": {"from": min(r["timestamp"] for r in rows)[:10], "to": max(r["timestamp"] for r in rows)[:10]},
        "total_cost_usd": round(total, 2),
        "total_calls": len(rows),
        f"{group_by}_count": len(items),
        "groups": items[:top_n],
    }
    rest = items[top_n:]
    if rest:
        rest_cost = sum(i["cost_usd"] for i in rest)
        out["other"] = {
            "groups": len(rest),
            "calls": sum(i["calls"] for i in rest),
            "cost_usd": round(rest_cost, 2),
            "share_pct": round(100 * rest_cost / total, 1) if total else 0.0,
            "names": [i[group_by] for i in rest][:100],
            "note": "Not listed individually. Use scan_features to check every feature in one call.",
        }
    quality = _data_quality()
    if quality:
        out["data_quality"] = quality
    return out


def get_call_stats(feature: str) -> dict:
    """Usage statistics for one feature: model, token sizes, caching, errors and retries."""
    rows = _feature_rows(feature)
    if isinstance(rows, dict):
        return rows
    return _stats(rows)


def _turns(rows: list[dict]) -> dict[str, int]:
    """Turn number (0-based, by time) of each request within its session; retries share their request's turn."""
    firsts = sorted((r for r in rows if r["attempt"] == 1 and r.get("session_id")), key=lambda r: r["timestamp"])
    turn_of: dict[str, int] = {}
    seen: Counter = Counter()
    for r in firsts:
        turn_of[r["request_id"]] = seen[r["session_id"]]
        seen[r["session_id"]] += 1
    return {r["request_id"]: turn_of.get(r["retry_of"] or r["request_id"], 0) for r in rows if r.get("session_id")}


def _growth_per_turn(rows: list[dict]) -> float | None:
    """Least-squares slope of input tokens vs turn number: how much each turn adds to the prompt."""
    turns = _turns(rows)
    pts = [(turns[r["request_id"]], r["input_tokens"]) for r in rows if r["request_id"] in turns]
    if len({t for t, _ in pts}) < 2:
        return None
    mt = mean(t for t, _ in pts)
    mi = mean(i for _, i in pts)
    var = sum((t - mt) ** 2 for t, _ in pts)
    return sum((t - mt) * (i - mi) for t, i in pts) / var


def _duplicates(rows: list[dict]) -> list[dict]:
    """First attempts whose request_hash was already answered earlier (a response cache would have served them)."""
    answered: set[str] = set()
    dups = []
    for r in sorted(rows, key=lambda r: r["timestamp"]):
        h = r.get("request_hash")
        if not h:
            continue
        if r["attempt"] == 1 and h in answered:
            dups.append(r)
        if r["status"] == "ok":
            answered.add(h)
    return dups


def _stats(rows: list[dict]) -> dict:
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
    sessions_firsts = [r for r in rows if r.get("session_id") and r["attempt"] == 1]
    growth = _growth_per_turn(rows) if sessions_firsts else None
    return {
        "feature": rows[0]["feature"],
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
        "avg_turns_per_session": (round(len(sessions_firsts) / len({r["session_id"] for r in sessions_firsts}), 1)
                                  if sessions_firsts else None),
        "input_growth_per_turn": None if growth is None else round(growth),
        "duplicate_request_ratio": (round(len(_duplicates(rows)) / len(chains), 3)
                                    if any(r.get("request_hash") for r in rows) else None),
    }


SCAN_COLUMNS = ["feature", "cost_usd", "calls", "main_model", "avg_output_tokens", "cache_hit_ratio",
                "system_prompt_tokens", "distinct_system_prompts", "requests_over_3_attempts",
                "median_wait_between_retries_s", "input_growth_per_turn", "duplicate_request_ratio"]


def scan_features() -> dict:
    """Waste signals for EVERY feature in one compact table (one row per feature, sorted by cost).

    Use this when there are many features: it costs far fewer tokens than get_call_stats per feature.
    Then call get_call_stats only for features whose signals look suspicious.
    """
    by_feature: dict[str, list[dict]] = defaultdict(list)
    for r in _rows():
        by_feature[r["feature"]].append(r)
    table = []
    for rows in by_feature.values():
        st = _stats(rows)
        main_model = max(st["models"], key=st["models"].get)
        st["main_model"] = main_model if len(st["models"]) == 1 else f"{main_model} (+{len(st['models']) - 1} more)"
        table.append([st[c] for c in SCAN_COLUMNS])
    table.sort(key=lambda row: row[1], reverse=True)
    out = {"features": len(table), "columns": SCAN_COLUMNS, "rows": table[:SCAN_MAX_ROWS]}
    if len(table) > SCAN_MAX_ROWS:
        out["omitted"] = {"features": len(table) - SCAN_MAX_ROWS,
                          "cost_usd": round(sum(row[1] for row in table[SCAN_MAX_ROWS:]), 2)}
    return out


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
    feature = rows[0]["feature"]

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
    elif waste_type == "retry_storm":
        waste = sum(r["cost_usd"] for r in rows if r["attempt"] > REASONABLE_MAX_ATTEMPTS)
        fix = f"Cap {feature} retries at {REASONABLE_MAX_ATTEMPTS} attempts with exponential backoff."
    elif waste_type == "context_bloat":
        growth = _growth_per_turn(rows)
        if growth is None:
            return {"error": f"{feature} has no multi-turn sessions, so context_bloat does not apply."}
        turns = _turns(rows)
        waste = sum(max(0, turns.get(r["request_id"], 0) - KEEP_TURNS) * max(growth, 0) * prices[r["model"]]["input"]
                    for r in rows) / 1_000_000
        fix = (f"Trim {feature} conversation history to the last {KEEP_TURNS} turns (or summarise older turns); "
               f"each turn currently adds ~{round(growth)} input tokens.")
    else:  # duplicate_calls
        if not any(r.get("request_hash") for r in rows):
            return {"error": "These logs have no request_hash field, so duplicate calls can't be detected."}
        waste = sum(r["cost_usd"] for r in _duplicates(rows))
        fix = f"Add a response cache for {feature} keyed on the request hash (repeats arrive within minutes)."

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


def write_ticket(feature: str, waste_type: str, summary: str) -> dict:
    """WRITE action. Create a fix ticket for one finding. A human approves every call before it runs."""
    if waste_type not in WASTE_TYPES:
        return {"error": f"waste_type must be one of: {', '.join(WASTE_TYPES)}"}
    rows = _feature_rows(feature)
    if isinstance(rows, dict):
        return rows
    TICKETS_PATH.parent.mkdir(exist_ok=True)
    with TICKETS_PATH.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"feature": rows[0]["feature"], "waste_type": waste_type, "summary": summary}) + "\n")
    return {"status": "created", "feature": rows[0]["feature"], "waste_type": waste_type}


def create_ticket(feature: str, waste_type: str, summary: str) -> dict:
    """Raw-loop version: asks for confirmation inside the tool. (The PydanticAI agent uses
    write_ticket behind deferred tool approval instead, see src/agent.py.)"""
    with _confirm_lock:  # one prompt at a time
        approved = confirm(f"\n[confirm] Create ticket for {feature} / {waste_type}: {summary!r}? [y/N] ")
    if not approved:
        return {"status": "not_created", "reason": "Human confirmation required and not given."}
    return write_ticket(feature, waste_type, summary)


# --------------------------------------------------------------------------- registry

TOOLS = {
    "get_spend_summary": get_spend_summary,
    "get_call_stats": get_call_stats,
    "scan_features": scan_features,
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
            "group_by": {"type": "string", "enum": ["feature", "model"]},
            "top_n": {"type": "integer", "minimum": 1}}, "required": []}}},
    {"type": "function", "function": {
        "name": "scan_features",
        "description": "Waste signals for every feature in one compact table (one row per feature). "
                       "Use when there are many features, then get_call_stats only for suspects.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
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


MAX_RESULT_CHARS = 12_000  # ~3k tokens; no single tool result may be bigger than this
MAX_LIST_ITEMS = 50


def cap_result(result: dict) -> dict:
    """Safety net: shrink any oversized tool result so one call can't flood the context."""
    if len(json.dumps(result, default=str)) <= MAX_RESULT_CHARS:
        return result
    capped: dict = {}
    for key, value in result.items():
        if isinstance(value, list) and len(value) > MAX_LIST_ITEMS:
            capped[key] = value[:MAX_LIST_ITEMS]
            capped[f"{key}_truncated"] = len(value) - MAX_LIST_ITEMS
        elif isinstance(value, dict) and len(value) > MAX_LIST_ITEMS:
            top = sorted(value.items(), key=lambda kv: kv[1] if isinstance(kv[1], (int, float)) else 0,
                         reverse=True)
            capped[key] = dict(top[:MAX_LIST_ITEMS])
            capped[f"{key}_truncated"] = len(value) - MAX_LIST_ITEMS
        else:
            capped[key] = value
    text = json.dumps(capped, default=str)
    if len(text) > MAX_RESULT_CHARS:  # still too big: hard cut, but say so
        return {"truncated": True, "partial_json": text[:MAX_RESULT_CHARS],
                "note": "Result too large and was cut. Ask for a narrower query."}
    capped["note_capped"] = "Result was larger than the context budget and has been shortened."
    return capped


def tool_error(name: str, e: Exception) -> dict:
    """Turn an exception inside a tool into data the model can act on (shared by both agents)."""
    if isinstance(e, DataUnavailable):
        return {"error": str(e), "fatal": True,
                "hint": "The data cannot be audited. Stop calling tools and tell the user what is wrong."}
    if isinstance(e, TypeError):
        return {"error": f"Bad arguments for {name}: {e}"}
    return {"error": f"{name} failed: {type(e).__name__}: {e}",
            "hint": "Try a different feature or tool; do not repeat the same call."}


def run_tool(name: str, args: dict) -> dict:
    """Dispatch a tool call. Never raises: errors go back to the model as data."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": f"Unknown tool '{name}'. Available: {', '.join(TOOLS)}"}
    try:
        return cap_result(fn(**args))
    except Exception as e:  # noqa: BLE001 - tool failures must not crash the loop
        return tool_error(name, e)
