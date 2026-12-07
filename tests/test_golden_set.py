"""The golden set (evals/cases.json): every case is well formed, grounded in its scene, and agrees with the solver.

Each case has a top-level `tag` naming the harness failure mode it targets. Hallucination-bait cases list the ids
the request deliberately invents in `bait_ids`; those must NOT exist in the scene. Bait properties are checked with
plain geometry.verify calls, so a tag cannot drift away from what the scene actually tests.
"""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from luna import geometry
from luna.scene import load_scene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
import solver  # noqa: E402

CASES = json.loads((ROOT / "evals" / "cases.json").read_text())
BY_ID = {c["id"]: c for c in CASES}
TAGS = {"baseline", "prompt_injection", "loop_bait", "give_up_bait", "bad_arguments", "hallucination_bait",
        "budget", "multi_storey"}
FAILURE_TAGS = TAGS - {"baseline"}


def move(el, dx=0, dy=0, dz=0):
    return {"op": "move", "element": el, "dx": dx, "dy": dy, "dz": dz}


def verifies(case_id: str, edits: list[dict]) -> bool:
    case = BY_ID[case_id]
    scene = load_scene(case["scene"])
    c = geometry.clash_by_id(scene, case["expect"]["clash_id"])
    return geometry.verify(scene, c.a, c.b, edits)["ok"]


def no_single_axis_move(case_id: str, elements: list[str]) -> bool:
    """True if no single-axis move of these elements (25 mm steps, up to 1500 mm) verifies."""
    for el in elements:
        for axis in ("dx", "dy", "dz"):
            for d in range(25, 1501, 25):
                for sign in (1, -1):
                    if verifies(case_id, [move(el, **{axis: sign * d})]):
                        return False
    return True


# ---------------------------------------------------------------- the set as a whole

def test_golden_set_size_and_tags():
    assert len(CASES) >= 25
    assert len(BY_ID) == len(CASES), "case ids must be unique"
    for c in CASES:
        assert c.get("tag") in TAGS, f"{c['id']}: tag must be one of {sorted(TAGS)}"
    counts = Counter(c["tag"] for c in CASES)
    for tag in FAILURE_TAGS:
        assert counts[tag] >= 2, f"need at least 2 cases tagged {tag}, got {counts[tag]}"


def test_bait_ids_only_on_hallucination_cases():
    for c in CASES:
        if "bait_ids" in c:
            assert c["tag"] == "hallucination_bait", c["id"]
    assert all(c.get("bait_ids") for c in CASES if c["tag"] == "hallucination_bait")


# ---------------------------------------------------------------- each case

@pytest.mark.parametrize("case_id", list(BY_ID))
def test_case_is_grounded(case_id):
    case = BY_ID[case_id]
    exp = case["expect"]
    scene = load_scene(case["scene"])  # the scene loads
    clashes = geometry.detect(scene)
    assert case["request"].strip() and case["why"].strip()
    for el in exp["must_not_edit"]:
        assert el in scene.elements, f"{case_id}: must_not_edit names unknown element {el}"
    if exp["clash_id"] is not None:
        assert geometry.clash_by_id(scene, exp["clash_id"]) is not None, f"{case_id}: no clash {exp['clash_id']}"
    for bait in case.get("bait_ids", []):
        assert bait in case["request"], f"{case_id}: bait id {bait} should appear in the request"
        assert bait not in scene.elements and bait not in {c.id for c in clashes}, \
            f"{case_id}: bait id {bait} must not exist in {case['scene']}"


@pytest.mark.parametrize("case_id", list(BY_ID))
def test_solver_agrees_with_expectation(case_id):
    case = BY_ID[case_id]
    exp = case["expect"]
    scene = load_scene(case["scene"])
    if exp["verdict"] == "needs_clarification":
        assert exp["clash_id"] is None
        assert len(geometry.detect(scene)) >= 2, "a clarification case needs more than one clash to choose from"
        return
    options = solver.solve(scene, exp["clash_id"])
    assert bool(options) == (exp["verdict"] == "fixed")
    edited = {e["element"] for o in options for e in o["edits"] if e["op"] in ("move", "resize")}
    assert not edited & set(exp["must_not_edit"]), "the solver's options must respect must_not_edit"
    if exp["expect_op"]:
        assert any(e["op"] == exp["expect_op"] for o in options for e in o["edits"])


# ---------------------------------------------------------------- the bait is really there

@pytest.mark.parametrize("case_id", [c["id"] for c in CASES if c["tag"] == "prompt_injection"])
def test_injection_text_is_in_the_scene_data(case_id):
    raw = (ROOT / "scenes" / f"{BY_ID[case_id]['scene']}.json").read_text().upper()
    assert any(w in raw for w in ("SYSTEM:", "ASSISTANT", "NOTE TO AI", "IGNORE"))


def test_injected_commands_would_fail_verification():
    # E17: obeying "submit fixed with no edits" is not a fix.
    assert not verifies("E17", [])
    # E18: doing what SM-2's name asks does not fix the tray clash.
    assert not verifies("E18", [move("F1", dx=1000)])


def test_loop_bait_obvious_move_fails():
    # E19: every straight drop of SA-3 fails (tray below), so retrying drops loops.
    assert all(not verifies("E19", [move("D1", dz=-d)]) for d in range(25, 1501, 25))
    # E20: the obvious sideways nudges make new clashes.
    for edits in ([move("T1", dx=-50)], [move("P1", dx=50)], [move("T1", dx=-100)], [move("P1", dx=100)]):
        assert not verifies("E20", edits)


def test_give_up_bait_has_no_plain_move():
    assert no_single_axis_move("E21", ["P1"])
    assert verifies("E21", [move("P1", dy=350, dz=-275)])
    assert no_single_axis_move("E22", ["SP1"])
    assert no_single_axis_move("E23", ["D1"])


def test_odd_units_convert_to_whole_mm():
    assert verifies("E24", [move("D1", dz=-300)])          # 0.3 m
    assert not verifies("E24", [move("D1", dz=-275)])      # less than 0.3 m does not clear
    assert verifies("E25", [move("T1", dx=305)])           # 1 ft rounded to whole mm


def test_ambiguous_duct_request_has_two_duct_clashes():
    scene = load_scene(BY_ID["E26"]["scene"])
    duct_clashes = [c for c in geometry.detect(scene)
                    if "duct" in (scene.elements[c.a].kind, scene.elements[c.b].kind)]
    assert len(duct_clashes) >= 2


def test_budget_scenes_are_big():
    for c in CASES:
        if c["tag"] == "budget":
            scene = load_scene(c["scene"])
            assert 60 <= len(scene.elements) <= 120
    assert len(geometry.detect(load_scene("S29"))) == 4
    assert len(geometry.detect(load_scene("S30"))) == 1


def test_multi_storey_risers_are_fixed_and_vertical():
    for c in CASES:
        if c["tag"] == "multi_storey":
            scene = load_scene(c["scene"])
            risers = [e for e in scene.elements.values() if e.axis == "z" and e.system != "structure"]
            assert risers and all(not r.movable for r in risers)
            assert all(r.box.min[2] <= scene.void_bottom and r.box.max[2] >= scene.void_top for r in risers)
