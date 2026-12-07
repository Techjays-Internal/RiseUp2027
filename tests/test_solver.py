"""The brute-force solver is the ground truth for the evals, so check it agrees with every case in cases.json."""
import json
import sys
import time
from pathlib import Path

import pytest

from luna import geometry
from luna.scene import list_scene_ids, load_scene

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "evals"))
import solver  # noqa: E402

CASES = json.loads((ROOT / "evals" / "cases.json").read_text())
BY_ID = {c["id"]: c for c in CASES}


def edited(options: list[dict]) -> set[str]:
    """Elements changed by move or resize (an opening's host is not edited)."""
    return {e["element"] for o in options for e in o["edits"] if e["op"] in ("move", "resize")}


def test_cases_file_shape():
    assert [c["id"] for c in CASES] == [f"E{n:02d}" for n in range(1, len(CASES) + 1)]
    assert {c["scene"] for c in CASES} <= set(list_scene_ids())
    for c in CASES:
        assert c["request"].strip() and c["why"].strip()
        assert set(c["expect"]) == {"verdict", "clash_id", "must_not_edit", "expect_op", "max_steps"}
        assert c["expect"]["verdict"] in ("fixed", "no_verified_fix", "needs_clarification")
        assert c["expect"]["expect_op"] in (None, "move", "resize", "opening")


@pytest.mark.parametrize("case_id", list(BY_ID))
def test_solver_agrees_with_case(case_id):
    case = BY_ID[case_id]
    exp = case["expect"]
    scene = load_scene(case["scene"])
    for el in exp["must_not_edit"]:
        assert el in scene.elements, f"{case_id}: must_not_edit names unknown element {el}"
    if exp["verdict"] == "needs_clarification":
        assert exp["clash_id"] is None
        assert len(geometry.detect(scene)) >= 2, "an ambiguous request needs more than one clash"
        return
    assert geometry.clash_by_id(scene, exp["clash_id"]) is not None
    assert solver.has_fix(scene, exp["clash_id"]) == (exp["verdict"] == "fixed")
    if exp["verdict"] == "fixed":
        options = solver.solve(scene, exp["clash_id"])
        assert not edited(options) & set(exp["must_not_edit"]), "the solver's top options must respect must_not_edit"
        if exp["expect_op"]:
            assert any(e["op"] == exp["expect_op"] for o in options for e in o["edits"])


@pytest.mark.parametrize("scene_id", list_scene_ids())
def test_every_option_reverifies(scene_id):
    scene = load_scene(scene_id)
    for clash in geometry.detect(scene):
        options = solver.solve(scene, clash.id)
        assert len(options) <= 3
        costs = [solver.edit_cost(o["edits"]) for o in options]
        assert costs == sorted(costs), "options are ranked by smallest change"
        for o in options:
            assert set(o) == {"title", "edits", "why"} and o["title"] and o["why"]
            assert geometry.verify(scene, clash.a, clash.b, o["edits"])["ok"], o
            assert all(scene.elements[el].system != "structure" for el in edited([o]))


def test_solver_is_fast():
    for scene_id in list_scene_ids():
        scene = load_scene(scene_id)
        for clash in geometry.detect(scene):
            t0 = time.perf_counter()
            solver.solve(scene, clash.id)
            assert time.perf_counter() - t0 < 2.0, f"{scene_id} {clash.id} is too slow"


def test_known_answers():
    s01 = solver.solve("S01", "C1")
    assert s01[0]["edits"] == [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]
    assert solver.solve("S05", "C1")[0]["edits"] == [
        {"op": "move", "element": "P1", "dx": 0, "dy": 0, "dz": 200}, {"op": "opening", "host": "B1", "through": "P1"}]
    assert solver.solve("S14", "C1")[0]["edits"] == [{"op": "opening", "host": "B1", "through": "P1"}]


def test_unknown_clash_and_costs():
    assert solver.solve("S01", "C9") == []
    assert not solver.has_fix("S01", "C9")
    assert solver.edit_cost([{"op": "move", "element": "D1", "dx": -25, "dy": 0, "dz": 100}]) == 125
    assert solver.edit_cost([{"op": "resize", "element": "D1", "width": 800, "height": 300},
                             solver.move("D1", "dz", -300)]) == 300 + solver.RESIZE_COST
    assert solver.edit_cost([{"op": "opening", "host": "B1", "through": "P1"}]) == solver.OPENING_COST
