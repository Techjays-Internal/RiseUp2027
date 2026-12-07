"""Unit tests for luna.geometry: clash detection, edits and verification (docs/DESIGN.md §2-6).

Scenes are built in memory with scene_from_dict; only scenes/S01.json is read from disk.
"""
import json

import pytest

from luna.geometry import apply_edits, check_pair, detect, gap, overlap, verify
from luna.scene import SCENES_DIR, Box, load_scene, scene_from_dict

# ---------------------------------------------------------------- helpers


def el(id, system, kind, axis, mn, mx, **extra):
    return {"id": id, "name": f"{kind} {id}", "system": system, "kind": kind, "axis": axis,
            "box": {"min": list(mn), "max": list(mx)}, **extra}


def make(*elements, default=25, rules=None, void=(2700, 3600)):
    return scene_from_dict({"id": "T", "void": {"bottom": void[0], "top": void[1]},
                            "default_clearance_mm": default, "clearance_rules": rules or {},
                            "elements": list(elements)})


def beam(id="B1", y0=4800, openings=True, **extra):
    """Beam along x, y y0..y0+200, z 3140-3600: depth 460, so the middle band is exactly z 3255-3485.
    Web openings (if allowed) up to 250 mm, between x 3000 and 6000."""
    if openings:
        extra["openings"] = {"max_size_mm": 250, "zone": [3000, 6000]}
    return el(id, "structure", "beam", "x", (0, y0, 3140), (9000, y0 + 200, 3600), **extra)


def pipe(id="P1", at=4400, z0=3300, size=150, axis="y", system="plumbing", kind="pipe", **extra):
    """Square service of `size`, running the full 9000 mm along `axis`; `at` is its start across the run."""
    if axis == "y":
        return el(id, system, kind, "y", (at, 0, z0), (at + size, 9000, z0 + size), **extra)
    return el(id, system, kind, "x", (0, at, z0), (9000, at + size, z0 + size), **extra)


def duct(id="D1", **extra):
    """600x400 supply duct along y, x 4200-4800, z 3100-3500 (as in S01)."""
    return el(id, "hvac", "duct", "y", (4200, 0, 3100), (4800, 9000, 3500), **extra)


def world():
    return make(
        beam("B1"),                                       # allows web openings
        beam("B2", y0=1800, openings=False),              # no web openings
        el("C1", "structure", "column", "z", (8600, 8600, 0), (8900, 8900, 3600)),
        duct("D1", can_resize=True),
        pipe("P1", at=5400),                              # crosses B1 inside its zone and middle band
        pipe("X1", at=4850, size=100, axis="x"),          # runs along B1, inside it
        pipe("G1", at=7000, z0=2800, system="drainage", kind="gravity_pipe"),
        pipe("S1", at=7600, z0=2800, size=100, system="fire", kind="sprinkler_main", movable=False),
        el("T1", "electrical", "tray", "y", (6000, 0, 2750), (6300, 9000, 2850)),  # tray, not can_resize
    )


def move(element, dx=0, dy=0, dz=0):
    return {"op": "move", "element": element, "dx": dx, "dy": dy, "dz": dz}


def resize(element, width, height):
    return {"op": "resize", "element": element, "width": width, "height": height}


def opening(host, through):
    return {"op": "opening", "host": host, "through": through}


def violations_of(scene, edits):
    return [(v["code"], v["element"]) for v in apply_edits(scene, edits)[1]]


def codes(scene, edits):
    return [code for code, _ in violations_of(scene, edits)]


def s01_with(*extra):
    data = json.loads((SCENES_DIR / "S01.json").read_text())
    data["elements"] += list(extra)
    return scene_from_dict(data)


S01_FIX = [move("D1", dz=-400)]  # duct drops under the beam: bottom 2700 = void bottom, 43 mm under the beam


# ---------------------------------------------------------------- overlap / gap


def test_overlap_returns_extent_per_axis():
    assert overlap(Box([0, 0, 0], [100, 100, 100]), Box([60, 30, 90], [200, 50, 300])) == [40, 20, 10]


def test_touching_faces_do_not_overlap():
    a = Box([0, 0, 0], [100, 100, 100])
    assert overlap(a, Box([100, 0, 0], [200, 100, 100])) is None
    assert overlap(a, Box([100, 100, 100], [200, 200, 200])) is None  # touching at a corner
    assert gap(a, Box([100, 0, 0], [200, 100, 100])) == 0


def test_touching_faces_are_a_clearance_clash_not_a_hard_one():
    under = el("D1", "hvac", "duct", "y", (4200, 0, 2740), (4800, 9000, 3140))  # top face on the beam's soffit
    [c] = detect(make(beam(), under))
    assert (c.kind, c.gap_mm, c.overlap_mm, c.required_mm) == ("clearance", 0, None, 25)
    assert detect(make(beam(), under, default=0)) == []  # no clearance needed: touching is fine


def test_gap_is_euclidean_and_rounded_down():
    a = Box([0, 0, 0], [10, 10, 10])
    assert gap(a, Box([40, 50, 0], [60, 60, 10])) == 50  # 30 and 40 apart -> 50
    assert gap(a, Box([11, 11, 11], [20, 20, 20])) == 1  # sqrt(3) -> 1
    assert gap(a, Box([5, 5, 5], [20, 20, 20])) == 0  # overlapping


@pytest.mark.parametrize("dist, expected", [(0, ("clearance", 0, None)), (24, ("clearance", 24, None)),
                                            (25, None), (40, None)])
def test_gap_below_required_clearance_is_a_clearance_clash(dist, expected):
    s = make(duct(), pipe("P1", at=4800 + dist, z0=3200))  # pipe `dist` mm east of the duct
    assert check_pair(s, "D1", "P1") == expected
    assert check_pair(s, "P1", "D1") == expected


def test_clearance_rules_take_the_max_with_the_default():
    tray = el("E1", "electrical", "tray", "y", (4840, 0, 3200), (5140, 9000, 3300))  # 40 mm east of the duct
    p = pipe("P1", at=4030, z0=3200)  # 20 mm west of the duct
    s = make(duct(), tray, p, rules={"electrical|hvac": 50, "hvac|plumbing": 10})
    assert s.required_clearance("D1", "E1") == s.required_clearance("E1", "D1") == 50
    assert s.required_clearance("D1", "P1") == 25  # a rule below the default does not lower it
    assert [(c.a, c.b, c.kind, c.gap_mm, c.required_mm) for c in detect(s)] == [
        ("D1", "E1", "clearance", 40, 50),
        ("D1", "P1", "clearance", 20, 25),
    ]


# ---------------------------------------------------------------- detect


def test_detect_ids_follow_sorted_pair_order():
    s = make(  # listed out of order on purpose
        pipe("P1", at=1000),  # through the beam: hard
        el("E1", "electrical", "tray", "y", (4830, 0, 3200), (5130, 4000, 3300)),  # 30 mm from D1, needs 50
        duct("D1"),  # through the beam: hard
        beam("B1", openings=False),
        rules={"electrical|hvac": 50},
    )
    found = [(c.id, c.a, c.b, c.kind) for c in detect(s)]
    assert found == [("C1", "B1", "D1", "hard"), ("C2", "B1", "P1", "hard"), ("C3", "D1", "E1", "clearance")]
    hard, clearance = detect(s)[0], detect(s)[2]
    assert hard.gap_mm == 0 and hard.overlap_mm == [600, 200, 360]
    assert clearance.gap_mm == 30 and clearance.overlap_mm is None and clearance.required_mm == 50


def test_detect_s01():
    [c] = detect(load_scene("S01"))
    assert c.to_dict() == {"id": "C1", "a": "B1", "b": "D1", "kind": "hard", "gap_mm": 0,
                           "overlap_mm": [600, 200, 357], "required_mm": 25}


def test_detect_skips_pairs_with_an_applied_opening():
    s = make(beam(), pipe())
    assert len(detect(s)) == 1
    s.openings_applied.add(("B1", "P1"))
    assert detect(s) == []


# ---------------------------------------------------------------- move rules


def test_structure_cannot_move_even_if_the_file_says_movable():
    s = make(beam(movable=True), pipe())
    new, violations, edited = apply_edits(s, [move("B1", dz=-100)])
    assert [(v["code"], v["element"]) for v in violations] == [("structure_cannot_move", "B1")]
    assert new.elements["B1"].box == s.elements["B1"].box and edited == set()
    assert codes(s, [resize("B1", 200, 400)]) == ["structure_cannot_move"]
    assert codes(world(), [move("C1", dx=100)]) == ["structure_cannot_move"]


def test_not_movable():
    s = world()
    new, violations, edited = apply_edits(s, [move("S1", dx=100)])
    assert [(v["code"], v["element"]) for v in violations] == [("not_movable", "S1")]
    assert new.elements["S1"].box == s.elements["S1"].box and edited == set()


def test_fixed_level_gravity_pipe_cannot_change_level_but_can_move_sideways():
    s = world()
    assert violations_of(s, [move("G1", dz=-50)]) == [("fixed_level", "G1")]
    new, violations, edited = apply_edits(s, [move("G1", dx=150)])
    assert violations == [] and edited == {"G1"}
    assert new.elements["G1"].box.min == [7150, 0, 2800]
    # fixed_z can also be set explicitly on any service
    assert codes(make(pipe(fixed_z=True)), [move("P1", dz=10)]) == ["fixed_level"]


# ---------------------------------------------------------------- resize rules


def test_cannot_resize():
    s = world()
    assert violations_of(s, [resize("P1", 150, 150)]) == [("cannot_resize", "P1")]  # pipes never resize
    assert codes(s, [resize("T1", 300, 100)]) == ["cannot_resize"]  # tray not marked can_resize
    assert codes(make(pipe(can_resize=True)), [resize("P1", 150, 150)]) == ["cannot_resize"]  # flag ignored on pipes


def test_area_too_small():
    s = world()  # D1 is 600x400 = 240000 mm²; 95% = 228000
    assert violations_of(s, [resize("D1", 500, 400)]) == [("area_too_small", "D1")]
    assert codes(s, [resize("D1", 569, 400)]) == ["area_too_small"]
    assert codes(s, [resize("D1", 570, 400)]) == []  # exactly 95% is allowed


def test_aspect_ratio():
    s = world()
    assert violations_of(s, [resize("D1", 1200, 200)]) == [("aspect_ratio", "D1")]  # 6:1
    assert codes(s, [resize("D1", 200, 1200)]) == ["aspect_ratio"]  # 1:6
    assert codes(s, [resize("D1", 1000, 250)]) == []  # exactly 4:1 is allowed


def test_resize_keeps_the_bottom_and_the_centre_line_fixed():
    s = world()
    new, violations, edited = apply_edits(s, [resize("D1", 800, 300)])
    assert violations == [] and edited == {"D1"}
    b = new.elements["D1"].box
    assert (b.min, b.max) == ([4100, 0, 3100], [4900, 9000, 3400])  # centre x 4500, bottom 3100
    assert new.elements["D1"].cross_section() == (800, 300)
    assert s.elements["D1"].box.min == [4200, 0, 3100]  # the input scene is not changed

    # a duct running along x: its width is across y
    s2 = make(el("D2", "hvac", "duct", "x", (0, 1000, 3000), (9000, 1400, 3200), can_resize=True))
    b2 = apply_edits(s2, [resize("D2", 500, 200)])[0].elements["D2"].box
    assert (b2.min, b2.max) == ([0, 950, 3000], [9000, 1450, 3200])

    # after a move the resize is centred on the moved position
    b3 = apply_edits(s, [move("D1", dx=100), resize("D1", 800, 300)])[0].elements["D1"].box
    assert (b3.min, b3.max) == ([4200, 0, 3100], [5000, 9000, 3400])


# ---------------------------------------------------------------- opening rules


def test_opening_not_allowed_in_a_beam_without_openings():
    s = world()
    new, violations, edited = apply_edits(s, [opening("B2", "P1")])
    assert [(v["code"], v["element"]) for v in violations] == [("opening_not_allowed", "B2")]
    assert new.openings_applied == set() and edited == set()
    assert violations_of(s, [opening("D1", "P1")]) == [("opening_not_allowed", "D1")]  # host is not a beam


def test_opening_not_allowed_for_a_structural_through_element():
    s = world()
    assert violations_of(s, [opening("B1", "C1")]) == [("opening_not_allowed", "C1")]  # column
    assert violations_of(s, [opening("B1", "B2")]) == [("opening_not_allowed", "B2")]  # beam through beam


def test_opening_not_crossing():
    assert violations_of(world(), [opening("B1", "X1")]) == [("opening_not_crossing", "X1")]  # runs along the beam
    riser = el("V1", "plumbing", "pipe", "z", (4400, 4850, 2700), (4500, 4950, 3600))
    assert codes(make(beam(), riser), [opening("B1", "V1")]) == ["opening_not_crossing"]


def test_opening_too_big():
    assert violations_of(world(), [opening("B1", "D1")]) == [("opening_too_big", "D1")]  # 600 > 250
    assert codes(make(beam(), pipe(size=260, z0=3260)), [opening("B1", "P1")]) == ["opening_too_big"]


@pytest.mark.parametrize("at, expected", [
    (3000, []), (5850, []),  # touching the zone ends is fine
    (2000, ["opening_outside_zone"]),  # wholly before the zone
    (2900, ["opening_outside_zone"]),  # straddles the start
    (5900, ["opening_outside_zone"]),  # straddles the end
])
def test_opening_outside_zone(at, expected):
    assert codes(make(beam(), pipe(at=at)), [opening("B1", "P1")]) == expected


@pytest.mark.parametrize("z0, expected", [
    (3255, []), (3335, []),  # band is z 3255-3485 for a 460 mm deep beam
    (3254, ["opening_not_in_middle_band"]),  # 1 mm too low
    (3336, ["opening_not_in_middle_band"]),  # 1 mm too high
    (3150, ["opening_not_in_middle_band"]),
])
def test_opening_not_in_middle_band(z0, expected):
    assert codes(make(beam(), pipe(z0=z0)), [opening("B1", "P1")]) == expected


def test_valid_opening_resolves_the_clash():
    s = make(beam(), pipe())
    new, violations, edited = apply_edits(s, [opening("B1", "P1")])
    assert violations == [] and new.openings_applied == {("B1", "P1")} and edited == {"P1"}
    r = verify(s, "B1", "P1", [opening("B1", "P1")])
    assert r["ok"] and r["target_resolved"], r["summary"]


# ---------------------------------------------------------------- openings are checked at the end


@pytest.mark.parametrize("after, code", [
    (move("P1", dz=150), "opening_not_in_middle_band"),  # z 3450-3600: above the band
    (move("P1", dx=-1500), "opening_outside_zone"),  # x 2900-3050: straddles the zone start
])
def test_opening_then_moving_out_of_the_allowed_place_fails(after, code):
    s = make(beam(), pipe())
    edits = [opening("B1", "P1"), after]
    new, violations, _ = apply_edits(s, edits)
    assert [v["code"] for v in violations] == [code]
    assert new.openings_applied == set()
    r = verify(s, "B1", "P1", edits)
    assert not r["ok"] and not r["target_resolved"]


def test_moving_into_the_band_then_opening_is_ok():
    s = make(beam(), pipe(z0=3160))  # z 3160-3310: below the band
    assert codes(s, [opening("B1", "P1")]) == ["opening_not_in_middle_band"]
    r = verify(s, "B1", "P1", [move("P1", dz=140), opening("B1", "P1")])  # z 3300-3450
    assert r["ok"], r["summary"]
    # the order does not matter: the opening is judged on the final position
    assert verify(s, "B1", "P1", [opening("B1", "P1"), move("P1", dz=140)])["ok"]


def test_a_valid_opening_exempts_only_that_pair():
    s = make(beam("B1"), beam("B2", y0=1800, openings=False), pipe("P1", at=4400), pipe("P2", at=5400))
    assert [(c.a, c.b) for c in detect(s)] == [("B1", "P1"), ("B1", "P2"), ("B2", "P1"), ("B2", "P2")]
    new, violations, _ = apply_edits(s, [opening("B1", "P1")])
    assert violations == [] and new.openings_applied == {("B1", "P1")}
    assert [(c.a, c.b) for c in detect(new)] == [("B1", "P2"), ("B2", "P1"), ("B2", "P2")]
    assert verify(s, "B1", "P1", [opening("B1", "P1")])["ok"]
    for a, b in (("B1", "P2"), ("B2", "P1")):
        r = verify(s, a, b, [opening("B1", "P1")])
        assert not r["ok"] and not r["target_resolved"]


# ---------------------------------------------------------------- unknown / bad edits


@pytest.mark.parametrize("edit", [
    move("Z9", dz=-10), resize("Z9", 100, 100), opening("Z9", "P1"), opening("B1", "Z9"),
])
def test_unknown_element(edit):
    new, violations, edited = apply_edits(world(), [edit])
    assert [(v["code"], v["element"]) for v in violations] == [("unknown_element", "Z9")]
    assert edited == set() and new.openings_applied == set()


@pytest.mark.parametrize("edit", [
    {"op": "rotate", "element": "D1", "degrees": 90},
    {"element": "D1", "dz": -100},  # no op at all
])
def test_unknown_op(edit):
    _, violations, edited = apply_edits(world(), [edit])
    assert [v["code"] for v in violations] == ["unknown_op"]
    assert edited == set()


@pytest.mark.parametrize("edits", [
    [move("D1", dz=-150.5)],  # not a whole number of mm
    [move("D1", dz="-150")],
    [move("D1", dz=None)],
    [move("D1", dz=True)],
    [resize("D1", 0, 400)],
    [],  # empty edit list
    move("D1", dz=-150),  # not a list
])
def test_bad_edit(edits):
    s = world()
    new, violations, edited = apply_edits(s, edits)
    assert [v["code"] for v in violations] == ["bad_edit"]
    assert edited == set() and new.elements["D1"].box == s.elements["D1"].box


def test_bad_edit_does_not_stop_later_edits_and_whole_floats_are_fine():
    s = world()
    new, violations, edited = apply_edits(s, [move("D1", dz=1.5), move("D1", dz=-150.0)])
    assert [v["code"] for v in violations] == ["bad_edit"]
    assert edited == {"D1"} and new.elements["D1"].box.min == [4200, 0, 2950]


# ---------------------------------------------------------------- ceiling void


def test_outside_ceiling_void():
    s = world()
    assert violations_of(s, [move("D1", dz=-500)]) == [("outside_ceiling_void", "D1")]  # bottom 2600 < 2700
    assert codes(s, [move("D1", dz=150)]) == ["outside_ceiling_void"]  # top 3650 > 3600
    assert codes(s, [resize("D1", 400, 600)]) == ["outside_ceiling_void"]  # grows up from a fixed bottom to 3700
    assert codes(s, [move("D1", dz=-400)]) == []  # bottom exactly on the void bottom
    assert codes(s, [move("D1", dz=100)]) == []  # top exactly on the void top


def test_only_edited_elements_are_checked_against_the_void():
    s = make(duct(), pipe("Q1", at=1000, z0=2500))  # Q1 already hangs below the void
    assert codes(s, [move("D1", dx=-100)]) == []
    assert violations_of(s, [move("Q1", dx=100)]) == [("outside_ceiling_void", "Q1")]


# ---------------------------------------------------------------- verify


def test_verify_s01_duct_drops_under_the_beam():
    s = load_scene("S01")
    r = verify(s, "B1", "D1", S01_FIX)
    assert r["ok"] and r["target_resolved"]
    assert r["violations"] == [] and r["new_clashes"] == []
    assert isinstance(r["summary"], str) and r["summary"].startswith("Verified")
    assert s.elements["D1"].box.min == [4200, 0, 3100]  # verify never changes the scene it is given
    assert verify(s, "D1", "B1", S01_FIX)["ok"]  # pair order does not matter


def test_verify_s01_drop_too_far_leaves_the_void():
    r = verify(load_scene("S01"), "B1", "D1", [move("D1", dz=-500)])
    assert not r["ok"] and r["target_resolved"] and r["new_clashes"] == []
    assert [(v["code"], v["element"]) for v in r["violations"]] == [("outside_ceiling_void", "D1")]
    assert "outside_ceiling_void" in r["summary"]


def test_verify_reports_a_new_clash_with_a_third_element():
    s = s01_with(el("P3", "plumbing", "pipe", "x", (0, 2000, 2900), (9000, 2150, 3050)))  # 50 mm under D1
    assert [(c.a, c.b) for c in detect(s)] == [("B1", "D1")]
    r = verify(s, "B1", "D1", S01_FIX)
    assert r["target_resolved"] and r["violations"] == [] and not r["ok"]
    assert [(c["a"], c["b"], c["kind"], c["gap_mm"]) for c in r["new_clashes"]] == [("D1", "P3", "hard", 0)]
    assert "new clash" in r["summary"]


def test_verify_does_not_count_a_clash_that_existed_before_as_new():
    tray = el("E1", "electrical", "tray", "y", (4830, 0, 2800), (5130, 4000, 3300))  # 30 mm from D1, needs 50
    s = s01_with(tray)
    assert [(c.a, c.b, c.kind) for c in detect(s)] == [("B1", "D1", "hard"), ("D1", "E1", "clearance")]
    r = verify(s, "B1", "D1", S01_FIX)
    assert r["ok"] and r["new_clashes"] == [], r["summary"]


@pytest.mark.parametrize("dz, kind", [
    (-50, "hard"),  # still through the beam
    (-380, "clearance"),  # 23 mm under the beam, needs 25
])
def test_verify_move_too_small_does_not_resolve_the_target(dz, kind):
    r = verify(load_scene("S01"), "B1", "D1", [move("D1", dz=dz)])
    assert not r["ok"] and not r["target_resolved"]
    assert r["violations"] == [] and r["new_clashes"] == []
    assert "still clash" in r["summary"] and kind in r["summary"]


def test_verify_unknown_element_in_the_pair():
    r = verify(load_scene("S01"), "B1", "Z9", S01_FIX)
    assert not r["ok"] and not r["target_resolved"]
    assert [v["code"] for v in r["violations"]] == ["unknown_element"]


@pytest.mark.parametrize("edits", [
    S01_FIX,
    [move("D1", dz=-500)],
    [move("D1", dz=-50)],
    [move("B1", dz=100)],
    [opening("B1", "D1")],
    [resize("D1", 300, 300)],
    [],
])
def test_verify_summary_is_a_non_empty_sentence(edits):
    r = verify(load_scene("S01"), "B1", "D1", edits)
    assert isinstance(r["summary"], str) and r["summary"].strip()
    assert r["ok"] == (r["target_resolved"] and not r["violations"] and not r["new_clashes"])


def test_move_too_far_is_refused_even_when_split_into_steps():
    s01 = load_scene("S01")
    one = verify(s01, "B1", "D1", [{"op": "move", "element": "D1", "dy": 6300}])
    two = verify(s01, "B1", "D1", [{"op": "move", "element": "D1", "dy": 1000},
                                   {"op": "move", "element": "D1", "dy": 1000}])
    assert not one["ok"] and "move_too_far" in [v["code"] for v in one["violations"]]
    assert not two["ok"] and "move_too_far" in [v["code"] for v in two["violations"]]
