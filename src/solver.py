"""Discount allocation solver and feasibility checker.

The agent never allocates. It produces a constraint set; this module decides
whether that set is satisfiable and, if so, finds the revenue-maximising
allocation under it.

Model: for every (date, segment, room_type) cell choose exactly one discount
level. Demand responds to the discount via a per-segment elasticity, so revenue
and spend are constants per (cell, level) and the problem stays a clean MILP.
"""
import json
from itertools import combinations
from pathlib import Path

import pulp

SOLVE_TIMEOUT_S = 20  # per CBC call; see build_and_solve
LEVELS = [round(0.05 * i, 2) for i in range(11)]  # 0% .. 50%


def load_scenario(scenario_id, root="data/scenarios"):
    return json.loads(Path(root, f"{scenario_id}.json").read_text())


def _demand(base, elasticity, level):
    return max(0, round(base * (1 + elasticity * level)))


def _cells(sc):
    for d in sc["dates"]:
        for s in sc["segments"]:
            for r in sc["room_types"]:
                yield d, s, r


def _matches(c, d, s, r):
    """Does constraint c apply to this cell?"""
    if "segment" in c and c["segment"] != s:
        return False
    if "room_type" in c and c["room_type"] != r:
        return False
    if "dates" in c and d not in c["dates"]:
        return False
    return True


def build_and_solve(sc, constraints):
    """Returns (status, allocation, revenue, spend). status is a pulp status string."""
    prob = pulp.LpProblem("discount_allocation", pulp.LpMaximize)
    x, rev, spend = {}, [], []

    for d, s, r in _cells(sc):
        base = sc["base_demand"][d][s][r]
        el, price = sc["elasticity"][s], sc["price"][r]
        for L in LEVELS:
            v = pulp.LpVariable(f"x_{d}_{s}_{r}_{int(L*100)}", cat="Binary")
            x[(d, s, r, L)] = v
            q = _demand(base, el, L)
            rev.append(price * (1 - L) * q * v)
            spend.append(price * L * q * v)
        prob += pulp.lpSum(x[(d, s, r, L)] for L in LEVELS) == 1

    total_spend = pulp.lpSum(spend)
    prob += pulp.lpSum(rev)
    prob += total_spend <= sc["budget"], "budget_total"

    # Rooms sold cannot exceed physical capacity.
    for d in sc["dates"]:
        for r in sc["room_types"]:
            sold = pulp.lpSum(
                _demand(sc["base_demand"][d][s][r], sc["elasticity"][s], L) * x[(d, s, r, L)]
                for s in sc["segments"] for L in LEVELS
            )
            prob += sold <= sc["capacity"][r], f"cap_{d}_{r}"

    total_capacity = sum(sc["capacity"].values())

    for i, c in enumerate(constraints):
        t = c.get("type")
        if t == "no_discount":
            for d, s, r in _cells(sc):
                if _matches(c, d, s, r):
                    for L in LEVELS:
                        if L > 0:
                            prob += x[(d, s, r, L)] == 0, f"c{i}_nd_{d}_{s}_{r}_{int(L*100)}"
        elif t == "max_discount":
            cap = float(c["value"])
            for d, s, r in _cells(sc):
                if _matches(c, d, s, r):
                    for L in LEVELS:
                        if L > cap + 1e-9:
                            prob += x[(d, s, r, L)] == 0, f"c{i}_md_{d}_{s}_{r}_{int(L*100)}"
        elif t == "min_occupancy":
            floor = float(c["value"])
            for d in c.get("dates", sc["dates"]):
                sold = pulp.lpSum(
                    _demand(sc["base_demand"][d][s][r], sc["elasticity"][s], L) * x[(d, s, r, L)]
                    for s in sc["segments"] for r in sc["room_types"] for L in LEVELS
                )
                prob += sold >= floor * total_capacity, f"c{i}_occ_{d}"
        elif t == "budget_share_cap":
            share = float(c["value"])
            for s in sc["segments"]:
                seg_spend = pulp.lpSum(
                    sc["price"][r] * L * _demand(sc["base_demand"][d][s][r], sc["elasticity"][s], L)
                    * x[(d, s, r, L)]
                    for d in sc["dates"] for r in sc["room_types"] for L in LEVELS
                )
                prob += seg_spend <= share * sc["budget"], f"c{i}_share_{s}"

        else:
            # No silent skip. An if/elif chain with no else turns an unknown
            # constraint type into a no-op: the rule vanishes and the model is
            # told the remaining set is satisfiable. toolschema.validate()
            # catches this first and explains it to the model; this raise is
            # the backstop for any caller that bypasses the tool layer.
            raise ValueError(
                f"constraint[{i}] has unknown type {t!r}; solver.py implements "
                f"no_discount, max_discount, min_occupancy, budget_share_cap")

    # CBC is a subprocess, so this is an external call with no natural ceiling.
    # find_conflicts() re-solves leave-one-out across the set - measured at
    # 5.4x one solve on S003 - so an unbounded hang multiplies. Nothing here
    # is slow today (0.06s a solve); the limit is insurance, not a fix.
    prob.solve(pulp.PULP_CBC_CMD(msg=0, timeLimit=SOLVE_TIMEOUT_S))
    status = pulp.LpStatus[prob.status]
    if status != "Optimal":
        return status, None, None, None

    alloc = {
        f"{d}|{s}|{r}": L
        for d, s, r in _cells(sc) for L in LEVELS
        if x[(d, s, r, L)].value() and x[(d, s, r, L)].value() > 0.5 and L > 0
    }
    return status, alloc, round(pulp.value(prob.objective)), round(pulp.value(total_spend))


def find_conflicts(sc, constraints, max_pairs=15):
    """Smallest set of constraints whose removal restores feasibility."""
    singles = [constraints[i] for i in range(len(constraints))
               if build_and_solve(sc, constraints[:i] + constraints[i + 1:])[0] == "Optimal"]
    if singles:
        return singles
    for a, b in list(combinations(range(len(constraints)), 2))[:max_pairs]:
        rest = [c for j, c in enumerate(constraints) if j not in (a, b)]
        if build_and_solve(sc, rest)[0] == "Optimal":
            return [constraints[a], constraints[b]]
    return []
