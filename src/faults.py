"""Fault injection for the tool layer. No API key, no gateway.

Week 2 Tuesday asks you to test by hand: kill a tool, return malformed data,
return an empty result. Doing it by hand once proves the tool survives today.
Writing it down as a script proves it still survives in week 5, which is the
part that matters, because the error paths are the code least likely to be
exercised by an ordinary run and so the most likely to rot unnoticed.

What this checks is one invariant, applied to every fault:

    a tool call returns something the model can read, or it returns nothing
    at all and the run dies. There is no third option.

An exception escaping dispatch() is the failure mode being tested for. It ends
the run, writes no trace line, and tells the model nothing - so the agent gets
no chance to recover and the operator gets no record of why.

    python src/faults.py

What this does NOT cover: how the model REACTS to these errors - whether it
repairs the arguments, retries blindly, or gives up. That needs a live model,
and it is the Thursday guardrail question (a cap on retries) as much as a
Tuesday one. Run it against the gateway when it is back up.
"""
import json
import sys

sys.path.insert(0, __file__.rsplit("src", 1)[0] + "src")

import solver
import tools

SCENARIO = "S003"
GOOD = json.dumps(json.load(
    open(__file__.rsplit("src", 1)[0] + "data/scenarios/S003.truth.json")
)["expected_constraints"])


def _check(name, call):
    """Run one injected fault. -> (ok, detail)."""
    try:
        result = call()
    except Exception as e:                      # noqa: BLE001 - that is the bug
        return False, f"raised {type(e).__name__}: {e}"
    if not isinstance(result, dict):
        return False, f"returned {type(result).__name__}, not a dict"
    if "error" not in result:
        return False, f"reported success on a fault: {json.dumps(result)[:120]}"
    return True, str(result["error"])[:100]


def killed_tool():
    """The solver process dies mid-call."""
    original = solver.build_and_solve
    solver.build_and_solve = lambda *a, **k: (_ for _ in ()).throw(
        RuntimeError("CBC terminated by signal"))
    tools.build_and_solve = solver.build_and_solve
    try:
        return _check("killed", lambda: tools.dispatch(
            "solve", {"constraints_json": GOOD}, SCENARIO))
    finally:
        solver.build_and_solve = original
        tools.build_and_solve = original


def malformed_data():
    """The scenario file on disk is corrupt."""
    original = solver.load_scenario
    solver.load_scenario = lambda *a, **k: json.loads("{not json")
    tools.load_scenario = solver.load_scenario
    try:
        return _check("malformed", lambda: tools.dispatch(
            "get_scenario_data", {}, SCENARIO))
    finally:
        solver.load_scenario = original
        tools.load_scenario = original


def empty_result():
    """The solver returns a shape the caller did not expect."""
    original = solver.build_and_solve
    solver.build_and_solve = lambda *a, **k: ("Optimal", {}, None, None)
    tools.build_and_solve = solver.build_and_solve
    try:
        return _check("empty", lambda: tools.dispatch(
            "solve", {"constraints_json": GOOD}, SCENARIO))
    finally:
        solver.build_and_solve = original
        tools.build_and_solve = original


def missing_scenario():
    """A scenario id with no file behind it."""
    return _check("missing", lambda: tools.dispatch(
        "get_scenario_data", {}, "S999"))


def unknown_tool():
    """A tool name the dispatcher does not implement."""
    return _check("unknown", lambda: tools.dispatch("refund_booking", {}, SCENARIO))


FAULTS = [
    ("tool killed mid-call", killed_tool),
    ("malformed data on disk", malformed_data),
    ("unexpected empty result", empty_result),
    ("scenario file missing", missing_scenario),
    ("tool that does not exist", unknown_tool),
]


def main():
    print(f"injecting {len(FAULTS)} faults into the tool layer\n")
    failed = 0
    for label, fn in FAULTS:
        ok, detail = fn()
        print(f"  {'PASS' if ok else 'FAIL'}  {label:26}  {detail}")
        failed += not ok

    # A fault injector that cannot fail is decoration. Prove the check bites.
    control_ok, _ = _check("control", lambda: tools.dispatch(
        "validate_constraints", {"constraints_json": GOOD}, SCENARIO))
    print(f"\n  {'FAIL' if control_ok else 'PASS'}  control: a clean call is "
          f"NOT reported as an error")
    failed += control_ok

    print(f"\n{'all faults handled' if not failed else str(failed) + ' FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
