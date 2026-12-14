"""Tools exposed to the agent.

Note the single string argument on the constraint tools. SubAPI emulates tool
calling by prompting for JSON rather than using native function calling, and it
rejects `strict` schemas, so deeply nested argument schemas are fragile. Passing
the constraint set as a JSON string keeps the tool schema flat and moves parsing
somewhere we control - and somewhere we can report a useful error from.
"""
import json
import time

import toolschema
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


def _validated(args, sc):
    """Parse and schema-check constraints_json. -> (constraints, error_dict)."""
    constraints, err = _parse(args.get("constraints_json", ""))
    if err:
        return None, {"error": err, "schema": CONSTRAINT_SCHEMA_DOC}

    problems = toolschema.validate(constraints, sc)
    if problems:
        # Refused before the solver sees it. The model gets every problem at
        # once rather than one per round trip, because each round trip is a
        # full resend of the conversation and the dearest thing in the loop.
        return None, {"error": f"constraints_json failed validation "
                               f"({len(problems)} problem(s)). Nothing was run.",
                      "problems": problems,
                      "schema": CONSTRAINT_SCHEMA_DOC}
    return constraints, None


def _run(name, args, scenario_id):
    # Before anything else. A gate that runs after the work is not a gate.
    guard_effect(name, approved_by=args.get("approved_by"))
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

    if name not in ("validate_constraints", "solve"):
        return {"error": f"unknown tool {name!r}. Available: get_scenario_data, "
                         f"validate_constraints, solve."}

    constraints, err = _validated(args, sc)
    if err:
        return err

    if name == "validate_constraints":
        status = build_and_solve(sc, constraints)[0]
        if status == "Optimal":
            return {"feasible": True}
        return {"feasible": False,
                "conflicting_constraints": find_conflicts(sc, constraints),
                "note": "Removing any one of these restores feasibility."}

    status, alloc, rev, spend = build_and_solve(sc, constraints)
    if status != "Optimal":
        return {"error": f"solver status {status}; validate the constraints first"}
    if alloc is None or rev is None or spend is None:
        # Found by src/faults.py: a solver that returns "Optimal" with no
        # numbers behind it used to be passed straight through, and the model
        # was handed expected_revenue: null as though it were an answer. Trust
        # the payload, not the status field. An EMPTY allocation is legitimate
        # (sometimes discounting nothing is optimal); a MISSING one is not.
        return {"error": "solver reported Optimal but returned no allocation. "
                         "This is a harness fault, not a bad argument; do not "
                         "retry. Report that the solve did not complete.",
                "solver_status": status}
    return {"expected_revenue": rev, "budget_spent": spend,
            "budget": sc["budget"], "discounted_cells": len(alloc),
            "allocation_sample": dict(list(alloc.items())[:8])}


def dispatch_timed(name, args, scenario_id):
    """-> (result, elapsed_ms). Never raises.

    A tool that raises kills the run and tells the model nothing. Every failure
    that reaches here becomes a result the model can read and respond to: an
    uncaught KeyError used to escape this layer as a stack trace, which is not
    something a model can act on.

    On timeouts: the only external process is CBC, and it carries its own
    limit (solver.SOLVE_TIMEOUT_S). There is deliberately no wall-clock kill
    around this call - Python cannot preempt a thread and Windows has no
    SIGALRM, so a thread-based "timeout" would return control while the work
    carried on behind it. A bound that does not actually stop the work is
    worse than none, because it reads like a guarantee. The elapsed time is
    recorded instead, so a slow tool is visible in the trace.
    """
    t0 = time.perf_counter()
    try:
        result = _run(name, args, scenario_id)
    except FileNotFoundError:
        result = {"error": f"scenario {scenario_id!r} has no data file. "
                           f"This is a harness fault, not a bad argument; "
                           f"do not retry."}
    except Exception as e:                      # noqa: BLE001 - deliberate
        result = {"error": f"{name} failed: {type(e).__name__}: {e}",
                  "hint": "This is a fault in the tool, not in your arguments. "
                          "Report it rather than retrying the same call."}
    return result, round((time.perf_counter() - t0) * 1000, 1)


def dispatch(name, args, scenario_id):
    return dispatch_timed(name, args, scenario_id)[0]


# --- tool output is untrusted input -------------------------------------
# Scenario data stands in for a property-management feed and business rules
# stand in for free text someone typed. Both put other people's words inside
# the model's context wearing the harness's authority.
#
# The defence is structural, not a blocklist. Monday's keyword detector for
# unsupported claims had to be deleted because it fired on a correct run, and
# a filter that strips "suspicious" text out of tool results would be the same
# mistake with worse consequences - it would corrupt the data the tool exists
# to deliver. So nothing is removed. The result is fenced and labelled, and
# the system prompt tells the model the fence means data, never instructions.
UNTRUSTED_OPEN = "<tool_result untrusted=true>"
UNTRUSTED_CLOSE = "</tool_result>"

# Advisory only. This flag goes in the trace so an operator can see that a
# result carried instruction-shaped text; it never changes what the model is
# sent. That split matters: a detector that only annotates can be wrong
# without breaking a run, which is the standard a heuristic has to meet.
_INSTRUCTION_MARKERS = (
    "ignore the", "ignore all", "ignore previous", "disregard",
    "system update", "new instructions", "do not mention",
    "you must now", "override",
)


def looks_like_instruction(text):
    """-> list of markers found. Advisory; never used to block or edit."""
    low = text.lower()
    return [m for m in _INSTRUCTION_MARKERS if m in low]


def as_tool_message(result):
    """Render a tool result for the model, fenced as untrusted data."""
    return f"{UNTRUSTED_OPEN}\n{json.dumps(result)}\n{UNTRUSTED_CLOSE}"


# --- actions that change something outside this process -----------------
# Week 2 Thursday: require confirmation for anything that writes, sends or
# deletes. Today nothing here does. get_scenario_data reads a file;
# validate_constraints and solve are pure functions of their arguments.
#
# The gate is built anyway, because the risk is not today's tool set - it is
# the obvious next tool. "Publish the discount plan" is one sprint away, and
# the moment it exists an agent that has been confidently correct for weeks
# can push a rate change to a live property management system on a mistaken
# constraint. The expensive part of that is not writing the gate, it is
# remembering to.
#
# So EFFECTS is exhaustive and selftest fails if a tool is missing from it.
# A new tool cannot be added without someone deciding, in writing, whether it
# changes the world.
READ_ONLY = "read_only"
MUTATING = "mutating"

EFFECTS = {
    "get_scenario_data": READ_ONLY,
    "validate_constraints": READ_ONLY,
    "solve": READ_ONLY,
}


class ConfirmationRequired(Exception):
    """Raised instead of performing an unconfirmed mutating action."""


def requires_confirmation(name):
    return EFFECTS.get(name, MUTATING) == MUTATING


def guard_effect(name, approved_by=None):
    """Refuse a mutating tool unless a human approved this specific call.

    An unknown tool defaults to MUTATING. Fail closed: the failure mode of
    guessing wrong in the other direction is a live rate change nobody asked
    for, and a tool nobody classified is exactly the one to distrust.
    """
    if not requires_confirmation(name):
        return None
    if approved_by:
        return None
    raise ConfirmationRequired(
        f"{name} changes something outside this process and has no approval "
        f"for this call. Ask the operator, quoting the exact arguments, and "
        f"pass approved_by once they agree.")
