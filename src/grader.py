"""Score a predicted constraint set against the answer key.

Two match modes, reported separately and deliberately:

  strict  - every field must match, date sets included.
  lenient - type, value and segment/room scope must match; date sets are
            compared only by whether both are scoped or both global.

The gap between them isolates one specific failure: the prose says "midweek"
and "weekend" without defining which days those are. A strict-only score would
blame the model for an ambiguity in the data.
"""
import json
from pathlib import Path


def _key(c, strict):
    k = [c.get("type"), round(float(c["value"]), 3) if "value" in c else None,
         c.get("segment", "*"), c.get("room_type", "*")]
    if strict:
        k.append(tuple(sorted(c.get("dates", []))) or "*")
    else:
        k.append("scoped" if c.get("dates") else "*")
    return tuple(k)


def score_constraints(predicted, truth, strict):
    if predicted is None:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "missed": len(truth),
                "invented": 0}
    p = [_key(c, strict) for c in predicted if isinstance(c, dict) and "type" in c]
    t = [_key(c, strict) for c in truth]
    remaining, hits = list(t), 0
    for k in p:
        if k in remaining:
            remaining.remove(k)
            hits += 1
    if not p and not t:
        # Nothing to find and nothing claimed is a perfect answer, not an
        # empty one. Before this guard, precision fell through to 0.0 and the
        # two scenarios whose correct answer is "no constraints at all" -
        # S203 and S312 - scored f1 0.0 for getting it right, and 0.0 again
        # for getting it wrong. A case that returns the same score either way
        # is not scoring anything.
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0, "missed": 0,
                "invented": 0}
    precision = hits / len(p) if p else 0.0
    recall = hits / len(t) if t else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(f1, 3), "missed": len(remaining), "invented": len(p) - hits}


def classify(strict, lenient, expected, claimed):
    """Name the failure, not just the score.

    An F1 of 0.91 with a wrong feasibility call can mean two very different
    things, and the fix differs. The one that matters most here is
    silent_relaxation: the agent found the conflict, dropped the offending rule
    and solved anyway. The prompt forbids it, the architecture permits it, and
    an averaged score hides it completely.
    """
    if claimed == expected and lenient["f1"] == 1.0:
        return "ok"
    if claimed and not expected:
        if lenient["missed"] > 0:
            return "silent_relaxation"     # dropped a rule, then solved
        return "false_feasible"            # claimed feasible, set intact
    if not claimed and expected:
        return "false_infeasible"          # refused a solvable problem
    if lenient["invented"] > 0:
        return "invented_constraint"
    if lenient["missed"] > 0:
        return "missed_constraint"
    if strict["f1"] < lenient["f1"]:
        return "wrong_date_scope"          # right rule, wrong days
    return "other"


def grade(scenario_id, predicted, claimed_feasible, root="data/scenarios"):
    truth = json.loads(Path(root, f"{scenario_id}.truth.json").read_text())
    expected = truth["expected_feasible"]
    strict = score_constraints(predicted, truth["expected_constraints"], True)
    lenient = score_constraints(predicted, truth["expected_constraints"], False)
    claimed = bool(claimed_feasible)
    return {
        "scenario": scenario_id,
        "strict": strict,
        "lenient": lenient,
        "feasibility_expected": expected,
        "feasibility_claimed": claimed,
        "feasibility_correct": claimed == expected,
        "failure_mode": classify(strict, lenient, expected, claimed),
    }
