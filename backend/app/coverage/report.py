"""Standard Territory Coverage Report — one schema, every territory/manager.

PM-track deliverable (WEEK1-PLAN.md §2): the shape below must be identical
regardless of which territory/absence event produced it.
"""

import json
import sqlite3


def build_report(state: dict, created_at: str) -> dict:
    event = state["event"]
    territory = state["territory"]
    candidates = state["candidates"]
    ranking = state.get("ranking") or []
    rank_by_so_id = {r["so_id"]: r for r in ranking}

    shortlist = [
        {
            **c.to_llm_dict(),
            "rank": rank_by_so_id.get(c.so_id, {}).get("rank"),
            "llm_confidence": rank_by_so_id.get(c.so_id, {}).get("confidence"),
            "llm_rationale": rank_by_so_id.get(c.so_id, {}).get("rationale"),
        }
        for c in candidates
    ]

    return {
        "report_type": "territory_coverage",
        "generated_at": created_at,
        "territory": {
            "territory_id": territory.territory_id,
            "name": territory.name,
            "region_code": territory.region_code,
            "demand_tier": territory.demand_tier,
            "primary_products": territory.primary_products,
        },
        "absence_event": {
            "event_id": event.event_id,
            "so_id": event.so_id,
            "start_date": event.start_date,
            "reason": event.reason,
        },
        "decision": state["decision"],
        "assigned_so_id": state.get("assigned_so_id"),
        "confidence": state.get("confidence"),
        "rationale": state.get("rationale"),
        "hold_reason": state.get("hold_reason"),
        "used_fallback_ranking": state.get("used_fallback", False),
        "shortlist": shortlist,
        # Inline per-step trace (tool calls, tokens, latency) — returned on every
        # run, no external tracing backend required.
        "trace": state.get("trace", []),
        "trace_summary": _trace_summary(state.get("trace", [])),
    }


def _trace_summary(trace: list[dict]) -> dict:
    llm_steps = [t for t in trace if t.get("type") == "llm"]
    tool_steps = [t for t in trace if t.get("type") == "tool"]
    return {
        "llm_calls": len(llm_steps),
        "tool_calls": len(tool_steps),
        "tools_used": sorted({t["name"] for t in tool_steps}),
        "total_tokens_in": sum(t.get("tokens_in") or 0 for t in llm_steps),
        "total_tokens_out": sum(t.get("tokens_out") or 0 for t in llm_steps),
        "total_latency_ms": sum(t.get("latency_ms") or 0 for t in trace),
    }


def load_cached_report(conn: sqlite3.Connection, event_id: str) -> dict | None:
    """Reconstruct a report from a previously saved assignment row, so the
    API doesn't re-call the LLM on every page load. Returns None if the
    event has never been run through the agent."""
    event_row = conn.execute(
        "SELECT * FROM absence_events WHERE event_id = ?", (event_id,)
    ).fetchone()
    if event_row is None:
        return None
    assignment_row = conn.execute(
        "SELECT * FROM assignments WHERE event_id = ? ORDER BY created_at DESC LIMIT 1",
        (event_id,),
    ).fetchone()
    if assignment_row is None:
        return None

    territory_row = conn.execute(
        "SELECT * FROM territories WHERE territory_id = ?", (event_row["territory_id"],)
    ).fetchone()
    shortlist = json.loads(assignment_row["shortlist_json"])

    return {
        "report_type": "territory_coverage",
        "generated_at": assignment_row["created_at"],
        "territory": {
            "territory_id": territory_row["territory_id"],
            "name": territory_row["name"],
            "region_code": territory_row["region_code"],
            "demand_tier": territory_row["demand_tier"],
            "primary_products": json.loads(territory_row["primary_products"]),
        },
        "absence_event": {
            "event_id": event_row["event_id"],
            "so_id": event_row["so_id"],
            "start_date": event_row["start_date"],
            "reason": event_row["reason"],
        },
        "decision": assignment_row["decision"],
        "assigned_so_id": assignment_row["assigned_so_id"],
        "confidence": assignment_row["confidence"],
        "rationale": assignment_row["rationale"],
        "hold_reason": assignment_row["hold_reason"],
        "used_fallback_ranking": None,
        "shortlist": shortlist,
        "event_status": event_row["status"],
    }


def save_assignment(conn: sqlite3.Connection, state: dict, report: dict, created_at: str) -> None:
    """Store the full rank-merged shortlist (report["shortlist"]), not just the
    bare candidates — load_cached_report() needs rank/llm_confidence/
    llm_rationale to reconstruct an identical report without re-ranking."""
    assignment_id = f"ASG-{state['event'].event_id}"
    conn.execute(
        "INSERT OR REPLACE INTO assignments (assignment_id, event_id, decision, "
        "assigned_so_id, confidence, rationale, hold_reason, shortlist_json, "
        "created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            assignment_id,
            state["event"].event_id,
            state["decision"],
            state.get("assigned_so_id"),
            state.get("confidence"),
            state.get("rationale"),
            state.get("hold_reason"),
            json.dumps(report["shortlist"]),
            created_at,
        ),
    )
    conn.commit()
