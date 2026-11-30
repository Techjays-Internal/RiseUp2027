"""Tools exposed to the agent.

Note the single string argument on the constraint tools. SubAPI emulates tool
calling by prompting for JSON rather than using native function calling, and it
rejects `strict` schemas, so deeply nested argument schemas are fragile. Passing
the constraint set as a JSON string keeps the tool schema flat and moves parsing
somewhere we control - and somewhere we can report a useful error from.
"""
import json

from solver import build_and_solve, find_conflicts, load_scenario

CONSTRAINT_SCHEMA_DOC = """Each constraint is an object:
  {"type":"no_discount", "segment":<opt>, "room_type":<opt>, "dates":[<opt>]}
  {"type":"max_discount", "value":<0..1>, "segment":<opt>, "room_type":<opt>, "dates":[<opt>]}
  {"type":"min_occupancy", "value":<0..1>, "dates":[...]}
  {"type":"budget_share_cap", "value":<0..1>}
Omitted scope fields mean "applies everywhere"."""

TOOLS = [
    {"type": "function", "function": {
        "name": "get_scenario_data",
        "description": "Dates, segments, room types, capacity, prices, elasticities, budget "
                       "and baseline occupancy for the scenario.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "validate_constraints",
        "description": "Check whether a constraint set is satisfiable. Returns feasible=true, "
                       "or feasible=false with the constraints that are causing the conflict.",
        "parameters": {"type": "object", "properties": {
            "constraints_json": {"type": "string",
                                 "description": "JSON array of constraint objects."}},
            "required": ["constraints_json"]}}},
    {"type": "function", "function": {
        "name": "solve",
        "description": "Find the revenue-maximising allocation under a feasible constraint set.",
        "parameters": {"type": "object", "properties": {
            "constraints_json": {"type": "string",
                                 "description": "JSON array of constraint objects."}},
            "required": ["constraints_json"]}}},
]


def _parse(raw):
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as e:
        return None, f"constraints_json is not valid JSON: {e}. Send a JSON array."
    if not isinstance(parsed, list):
        return None, "constraints_json must be a JSON array of constraint objects."
    return parsed, None


def dispatch(name, args, scenario_id):
    sc = load_scenario(scenario_id)
    if name == "get_scenario_data":
        total_cap = sum(sc["capacity"].values())
        baseline = {
            d: round(sum(sc["base_demand"][d][s][r] for s in sc["segments"]
                         for r in sc["room_types"]) / total_cap, 3)
            for d in sc["dates"]}
        return {k: sc[k] for k in ("dates", "segments", "room_types", "capacity",
                                   "price", "elasticity", "budget")} | {
            "baseline_occupancy_by_date": baseline}

    constraints, err = _parse(args.get("constraints_json", ""))
    if err:
        return {"error": err}

    if name == "validate_constraints":
        status = build_and_solve(sc, constraints)[0]
        if status == "Optimal":
            return {"feasible": True}
        return {"feasible": False,
                "conflicting_constraints": find_conflicts(sc, constraints),
                "note": "Removing any one of these restores feasibility."}

    if name == "solve":
        status, alloc, rev, spend = build_and_solve(sc, constraints)
        if status != "Optimal":
            return {"error": f"solver status {status}; validate the constraints first"}
        return {"expected_revenue": rev, "budget_spent": spend,
                "budget": sc["budget"], "discounted_cells": len(alloc),
                "allocation_sample": dict(list(alloc.items())[:8])}

    return {"error": f"unknown tool {name}"}
