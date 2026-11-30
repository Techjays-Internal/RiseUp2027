"""Baseline with no model: what a VLOOKUP in Excel gives you.

Exact matches are cleared; every other book row is called NOT_FILED and every other 2B row
MISSING_IN_BOOKS. The eval uses it to show what the agent's judgement adds.
"""

from __future__ import annotations

import json

from ..tools import Workspace, run_tool


def run_rules(ws: Workspace, tracer, **_) -> tuple[str, str]:
    run_tool(ws, tracer, "reconcile_exact", {})
    decisions = [
        {"row_id": r, "category": "NOT_FILED" if r.startswith("B") else "MISSING_IN_BOOKS", "note": "no exact match"}
        for r in ws.open_rows()
    ]
    if decisions:
        run_tool(ws, tracer, "record_decisions", {"decisions": decisions})
    summary = json.loads(run_tool(ws, tracer, "compute_itc_summary", {}))
    for gstin, rows in summary["suppliers_needing_follow_up"].items():
        run_tool(ws, tracer, "draft_supplier_email", {"gstin": gstin, "row_ids": rows})
    return "Rules baseline: exact matches cleared; everything else marked NOT_FILED or MISSING_IN_BOOKS.", "completed"
