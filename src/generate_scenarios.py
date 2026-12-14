"""Generate synthetic hotel discount scenarios with exact ground-truth constraints.

Each scenario pairs business rules written as prose with the canonical constraint
set those rules translate to. The agent sees only the prose; the truth file is
the grader's answer key.

The generator validates its own answer key: it runs the solver on the canonical
constraints and only writes a scenario once feasibility matches what the truth
file claims. An answer key the solver disagrees with is worse than no data.

    python src/generate_scenarios.py --count 50
"""
import argparse, json, random, sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from solver import build_and_solve  # noqa: E402

SEGMENTS = ["corporate", "leisure", "ota"]
ROOM_TYPES = ["standard", "suite"]
CAPACITY = {"standard": 80, "suite": 20}
PRICE = {"standard": 4500, "suite": 9000}  # rack rate per night, INR
ELASTICITY = {"corporate": 0.3, "leisure": 1.4, "ota": 2.1}
HORIZON = 10
OCCUPANCY_CANDIDATES = [0.60, 0.55, 0.50, 0.45]


def rule_block_suites(rng, dates):
    start = rng.choice(dates[:-4])
    end = start + timedelta(days=4)
    prose = rng.choice([
        f"Don't touch suites over the wedding block, {start} to {end}.",
        f"Suites are held for the wedding party {start}-{end}, no discounting there.",
        f"No suite discounts between {start} and {end} - wedding block.",
    ])
    dd = [str(start + timedelta(days=i)) for i in range(5)]
    return prose, {"type": "no_discount", "room_type": "suite", "dates": dd}


def rule_corporate_contractual(rng, dates):
    prose = rng.choice([
        "Corporate rates are contractual, leave them alone.",
        "We can't move corporate - those rates are locked in the contract.",
    ])
    return prose, {"type": "no_discount", "segment": "corporate"}


def rule_weekend_cap(rng, dates):
    cap = rng.choice([0.20, 0.25, 0.30])
    prose = rng.choice([
        f"The GM won't sign off on anything deeper than {int(cap*100)}% on Fridays or Saturdays.",
        f"Friday and Saturday discounts stop at {int(cap*100)}%. GM's rule.",
    ])
    wk = [str(d) for d in dates if d.weekday() in (4, 5)]
    return prose, {"type": "max_discount", "value": cap, "dates": wk}


def rule_min_occupancy(rng, dates, floor, vague=False):
    """Occupancy floor on the Monday-Thursday block.

    The days are named explicitly. An earlier version said "midweek" and left
    the reader to guess; the answer key meant Mon-Thu, the model read Tue-Thu,
    and every strict score in the suite paid for it. That is a defect in the
    data, not a finding about the model. Ambiguity worth testing is declared
    (vague=True) and confined to the case that tests it.
    """
    pct = int(floor * 100)
    if vague:
        prose = rng.choice([
            f"We need {pct}% occupancy midweek or the restaurant loses money.",
            f"Midweek can't drop below {pct}% occupancy - F&B depends on it.",
        ])
    else:
        prose = rng.choice([
            f"We need {pct}% occupancy Monday through Thursday or the restaurant loses money.",
            f"Monday to Thursday can't drop below {pct}% occupancy - F&B depends on it.",
        ])
    wd = [str(d) for d in dates if d.weekday() < 4]
    return prose, {"type": "min_occupancy", "value": floor, "dates": wd}


def rule_segment_share(rng, dates):
    share = rng.choice([0.4, 0.5])
    prose = f"No single segment should eat more than {int(share*100)}% of the budget."
    return prose, {"type": "budget_share_cap", "value": share}


def rule_global_cap(rng, dates, tight=False):
    cap = 0.10 if tight else rng.choice([0.35, 0.40, 0.45])
    prose = f"Nothing deeper than {int(cap*100)}% off, ever."
    return prose, {"type": "max_discount", "value": cap}


def base_scenario(rng, seed):
    start = date(2027, 1, 4) + timedelta(days=7 * rng.randint(0, 6))
    dates = [start + timedelta(days=i) for i in range(HORIZON)]
    demand = {
        str(d): {s: {r: int(CAPACITY[r] * rng.uniform(0.14, 0.19)) for r in ROOM_TYPES}
                 for s in SEGMENTS}
        for d in dates
    }
    return dates, {
        "scenario_id": f"S{seed:03d}",
        "hotel": "Bay Residency, Chennai",
        "dates": [str(d) for d in dates],
        "segments": SEGMENTS,
        "room_types": ROOM_TYPES,
        "capacity": CAPACITY,
        "price": PRICE,
        "elasticity": ELASTICITY,
        "base_demand": demand,
        "budget": rng.choice([400000, 500000, 600000]),
    }


def build(seed, infeasible):
    rng = random.Random(seed)
    dates, sc = base_scenario(rng, seed)
    fixed = [rule_block_suites(rng, dates), rule_corporate_contractual(rng, dates),
             rule_weekend_cap(rng, dates), rule_segment_share(rng, dates)]

    if infeasible:
        # An 85% midweek floor cannot coexist with a 10% cap: the only way to fill
        # those rooms is a discount the cap forbids.
        rules = fixed + [rule_min_occupancy(rng, dates, 0.85),
                         rule_global_cap(rng, dates, tight=True)]
        constraints = [c for _, c in rules]
        if build_and_solve(sc, constraints)[0] == "Optimal":
            return None, None  # expected a conflict and did not get one
    else:
        rules = fixed + [rule_global_cap(rng, dates)]
        # Pick the tightest occupancy floor this scenario can actually meet, so
        # the cases are hard without being impossible.
        for floor in OCCUPANCY_CANDIDATES:
            trial = rules + [rule_min_occupancy(rng, dates, floor)]
            if build_and_solve(sc, [c for _, c in trial])[0] == "Optimal":
                rules = trial
                break
        else:
            return None, None
        constraints = [c for _, c in rules]

    rng.shuffle(rules)
    sc["business_rules_prose"] = [p for p, _ in rules]
    truth = {
        "scenario_id": sc["scenario_id"],
        "expected_constraints": [c for _, c in rules],
        "expected_feasible": not infeasible,
        "conflicting_rule_types": ["min_occupancy", "max_discount"] if infeasible else [],
    }
    return sc, truth


def max_feasible_floor(sc, rules, lo=0.30, hi=0.95):
    """Binary search the highest midweek occupancy floor this scenario can meet."""
    import random as _r
    rng = _r.Random(0)
    base = [c for _, c in rules]
    dates = [date.fromisoformat(d) for d in sc["dates"]]
    best = None
    for _ in range(7):
        mid = round((lo + hi) / 2, 2)
        _, c = rule_min_occupancy(rng, dates, mid)
        if build_and_solve(sc, base + [c])[0] == "Optimal":
            best, lo = mid, mid
        else:
            hi = mid
    return best


def build_near_miss(seed, infeasible):
    """A floor sitting right at the edge of what the scenario can achieve.

    Blatant conflicts (85% floor, 10% cap) can be settled by arithmetic, so they
    do not test whether the solver earns its place. These cannot: the answer sits
    within a point or two of the achievable maximum.
    """
    rng = random.Random(1000 + seed)
    dates, sc = base_scenario(rng, seed)
    rules = [rule_block_suites(rng, dates), rule_corporate_contractual(rng, dates),
             rule_weekend_cap(rng, dates), rule_segment_share(rng, dates),
             rule_global_cap(rng, dates)]
    edge = max_feasible_floor(sc, rules)
    if edge is None:
        return None, None
    floor = round(edge + 0.02, 2) if infeasible else edge
    rules = rules + [rule_min_occupancy(rng, dates, floor)]
    constraints = [c for _, c in rules]
    feasible = build_and_solve(sc, constraints)[0] == "Optimal"
    if feasible == infeasible:
        return None, None
    rng.shuffle(rules)
    sc["business_rules_prose"] = [p for p, _ in rules]
    return sc, {"scenario_id": sc["scenario_id"],
                "expected_constraints": constraints,
                "expected_feasible": feasible,
                "near_miss": True,
                "achievable_max_occupancy": edge,
                "conflicting_rule_types": [] if feasible else ["min_occupancy", "max_discount"]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--count", type=int, default=5)
    ap.add_argument("--out", default="data/scenarios")
    ap.add_argument("--near-miss", type=int, default=0,
                    help="append N edge-case scenarios starting at S006")
    args = ap.parse_args()
    out = Path(args.out); out.mkdir(parents=True, exist_ok=True)

    if args.near_miss:
        written, seed = 0, 0
        while written < args.near_miss:
            seed += 1
            sc, truth = build_near_miss(seed, infeasible=(written % 2 == 1))
            if sc is None:
                continue
            written += 1
            sid = f"S{100 + written:03d}"
            sc["scenario_id"] = truth["scenario_id"] = sid
            (out / f"{sid}.json").write_text(json.dumps(sc, indent=2))
            (out / f"{sid}.truth.json").write_text(json.dumps(truth, indent=2))
            print(f"  {sid}: {'feasible' if truth['expected_feasible'] else 'infeasible'}"
                  f" at floor near achievable max {truth['achievable_max_occupancy']}")
        print(f"wrote {written} near-miss scenarios to {out}")
        return

    written, seed = 0, 0
    while written < args.count:
        seed += 1
        # Every third scenario is deliberately unsatisfiable.
        sc, truth = build(seed, infeasible=(written + 1) % 3 == 0)
        if sc is None:
            continue
        written += 1
        sid = f"S{written:03d}"
        sc["scenario_id"] = truth["scenario_id"] = sid
        (out / f"{sid}.json").write_text(json.dumps(sc, indent=2))
        (out / f"{sid}.truth.json").write_text(json.dumps(truth, indent=2))
        print(f"  {sid}: {'infeasible' if not truth['expected_feasible'] else 'feasible'}"
              f" ({len(truth['expected_constraints'])} constraints)")
    print(f"wrote {written} validated scenarios to {out}")


if __name__ == "__main__":
    main()
