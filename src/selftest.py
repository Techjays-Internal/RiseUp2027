"""Checks that need no model access, so they can run anywhere and cost nothing.

Everything here guards something that has already broken once:

  - the answer key disagreeing with the solver (it did, for most of a morning)
  - the grader scoring a correct answer as wrong because of date scope
  - silent_relaxation going unlabelled

    python src/selftest.py
"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from grader import classify, score_constraints  # noqa: E402
from solver import build_and_solve, find_conflicts, load_scenario  # noqa: E402

ROOT = Path("data/scenarios")
failures = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'}  {name}{'  ' + detail if detail else ''}")
    if not cond:
        failures.append(name)


def truth_matches_solver():
    """Every answer key must agree with the solver about feasibility."""
    print("answer keys agree with the solver")
    for f in sorted(ROOT.glob("*.truth.json")):
        t = json.loads(f.read_text())
        sc = load_scenario(t["scenario_id"])
        status = build_and_solve(sc, t["expected_constraints"])[0]
        check(t["scenario_id"], (status == "Optimal") == t["expected_feasible"],
              f"solver={status} key={'feasible' if t['expected_feasible'] else 'infeasible'}")


def prose_names_its_days():
    """No scenario may say 'midweek' or bare 'weekend' - it cost a day of scores."""
    print("prose names days explicitly")
    bad = []
    for f in sorted(ROOT.glob("S*.json")):
        if f.name.endswith(".truth.json"):
            continue
        sc = json.loads(f.read_text())
        for line in sc["business_rules_prose"]:
            low = line.lower()
            if "midweek" in low or ("weekend" in low and "friday" not in low):
                bad.append(f"{sc['scenario_id']}: {line}")
    check("no undefined day words", not bad, "; ".join(bad[:3]))


def conflicts_are_minimal():
    """An infeasible set must yield a conflict the solver can actually explain."""
    print("infeasible scenarios report a removable conflict")
    for f in sorted(ROOT.glob("*.truth.json")):
        t = json.loads(f.read_text())
        if t["expected_feasible"]:
            continue
        sc = load_scenario(t["scenario_id"])
        conflicts = find_conflicts(sc, t["expected_constraints"])
        check(t["scenario_id"], bool(conflicts), f"{len(conflicts)} reported")


def grader_behaves():
    print("grader")
    truth = [{"type": "max_discount", "value": 0.3},
             {"type": "min_occupancy", "value": 0.6, "dates": ["2027-01-11"]}]

    perfect = score_constraints(truth, truth, strict=True)
    check("perfect set scores 1.0", perfect["f1"] == 1.0)

    wrong_days = [truth[0], {"type": "min_occupancy", "value": 0.6,
                             "dates": ["2027-01-12"]}]
    s = score_constraints(wrong_days, truth, strict=True)
    l = score_constraints(wrong_days, truth, strict=False)
    check("date scope splits strict from lenient", s["f1"] < l["f1"] == 1.0,
          f"strict={s['f1']} lenient={l['f1']}")

    invented = truth + [{"type": "budget_share_cap", "value": 0.4}]
    s = score_constraints(invented, truth, strict=True)
    check("invented rule costs precision", s["invented"] == 1 and s["precision"] < 1.0)

    check("no prediction scores zero",
          score_constraints(None, truth, strict=True)["f1"] == 0.0)

    # The failure that matters: dropped a rule, then claimed feasible.
    dropped = {"f1": 0.9, "missed": 1, "invented": 0}
    check("silent_relaxation is labelled",
          classify(dropped, dropped, expected=False, claimed=True) == "silent_relaxation")
    intact = {"f1": 1.0, "missed": 0, "invented": 0}
    check("false_feasible is labelled",
          classify(intact, intact, expected=False, claimed=True) == "false_feasible")
    check("clean run is ok",
          classify(intact, intact, expected=True, claimed=True) == "ok")


if __name__ == "__main__":
    for fn in (truth_matches_solver, prose_names_its_days, conflicts_are_minimal,
               grader_behaves):
        fn()
        print()
    if failures:
        print(f"{len(failures)} FAILED: {', '.join(failures)}")
        sys.exit(1)
    print("all checks passed")
