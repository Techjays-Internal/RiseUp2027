"""Brute-force solver: the ground truth for the evals (docs/DESIGN.md §10).

No model is involved. The solver walks a small, explicit search space and keeps only the options that
`geometry.verify` passes. Luna suggests, the geometry code checks; this file only ever uses the checking half.

Search space, for the two elements of the clash:
  1. one move of a movable element along dx, dy or dz, in 25 mm steps up to ±1500 mm (dz = 0 for fixed_z);
  2. a resize of a can_resize element in 50 mm steps (area >= 95%, aspect <= 4), alone or with a dz move;
  3. a web opening in a host beam that allows one, alone or after one move of the through element;
  4. only if 1-3 find nothing: one move along two axes at once.

Ranking (smallest change first): cost = total |dx| + |dy| + |dz| in mm, plus a fixed penalty of
RESIZE_COST mm for a resize and OPENING_COST mm for a web opening. A move is cheapest, a resize means new
duct or tray fittings, and a web opening needs the structural engineer's approval, so it costs the most.

    uv run python evals/solver.py S01 C1     # options for one clash
    uv run python evals/solver.py S08        # every clash in a scene
"""
from __future__ import annotations

import math
import sys
import time

from luna import geometry
from luna.scene import Box, Scene, load_scene

STEP = 25            # move step, mm
MAX_MOVE = 1500      # largest single-axis move, mm
SIZE_STEP = 50       # resize step, mm
RESIZE_COST = 200    # penalty for a resize, in mm of movement
OPENING_COST = 400   # penalty for a web opening, in mm of movement
AXES = ("dx", "dy", "dz")
DIRECTION = {("dx", 1): "east", ("dx", -1): "west", ("dy", 1): "north", ("dy", -1): "south",
             ("dz", 1): "up", ("dz", -1): "down"}
DISTANCES = range(STEP, MAX_MOVE + 1, STEP)


# ---------------------------------------------------------------- small helpers

def move(el_id: str, axis: str, d: int) -> dict:
    """A move edit along one axis."""
    e = {"op": "move", "element": el_id, "dx": 0, "dy": 0, "dz": 0}
    e[axis] = d
    return e


def edit_cost(edits: list[dict]) -> int:
    """Ranking cost of a fix: total movement in mm plus the fixed resize and opening penalties."""
    total = 0
    for e in edits:
        if e["op"] == "move":
            total += abs(e["dx"]) + abs(e["dy"]) + abs(e["dz"])
        elif e["op"] == "resize":
            total += RESIZE_COST
        elif e["op"] == "opening":
            total += OPENING_COST
    return total


def _shift(box: Box, axis: str, d: int) -> Box:
    return box.moved(*(d if a == axis else 0 for a in AXES))


def _axes(el) -> list[str]:
    """Axes an element may move along (a fixed_z element keeps its level)."""
    return [a for a in AXES if not (a == "dz" and el.fixed_z)]


def _movable(el) -> bool:
    return el.system != "structure" and el.movable


def _clashes(scene: Scene, a: str, b: str, boxes: dict[str, Box]) -> bool:
    """Same test as geometry.check_pair, but on candidate boxes."""
    if geometry.pair(a, b) in scene.openings_applied:
        return False
    ba = boxes.get(a, scene.elements[a].box)
    bb = boxes.get(b, scene.elements[b].box)
    if geometry.overlap(ba, bb):
        return True
    return geometry.gap(ba, bb) < scene.required_clearance(a, b)


def _quick_ok(scene: Scene, before: set, target: tuple[str, str], boxes: dict[str, Box]) -> bool:
    """Cheap pre-check that mirrors verify for moves and resizes, so verify only runs on likely fixes."""
    for box in boxes.values():
        if box.min[2] < scene.void_bottom or box.max[2] > scene.void_top:
            return False
    if _clashes(scene, *target, boxes):
        return False
    for el_id in boxes:
        for other in scene.elements:
            p = geometry.pair(el_id, other)
            if other != el_id and p != target and p not in before and _clashes(scene, el_id, other, boxes):
                return False
    return True


def _sizes(el) -> list[tuple[int, int]]:
    """Lean cross-sections in 50 mm steps: for each height the narrowest legal width, and vice versa."""
    w0, h0 = el.cross_section()
    need = geometry.MIN_AREA_RATIO * w0 * h0
    top = 4 * max(w0, h0)
    out = set()
    for side in range(SIZE_STEP, top + 1, SIZE_STEP):
        other = math.ceil(need / side / SIZE_STEP) * SIZE_STEP
        for w, h in ((other, side), (side, other)):
            if max(w, h) / min(w, h) <= geometry.MAX_ASPECT and (w, h) != (w0, h0):
                out.add((w, h))
    # keep only sizes that no other candidate beats on both width and height
    return sorted(s for s in out if not any(o != s and o[0] <= s[0] and o[1] <= s[1] for o in out))


# ---------------------------------------------------------------- titles

def _name(scene: Scene, el_id: str) -> str:
    return f"{el_id} ({scene.elements[el_id].name})"


def _move_words(e: dict) -> str:
    parts = [f"{DIRECTION[(a, 1 if e[a] > 0 else -1)]} {abs(e[a])} mm" for a in AXES if e[a]]
    return " and ".join(parts)


def _describe(scene: Scene, edits: list[dict]) -> str:
    words = []
    for e in edits:
        if e["op"] == "move":
            words.append(f"move {e['element']} {_move_words(e)}")
        elif e["op"] == "resize":
            words.append(f"resize {e['element']} to {e['width']}x{e['height']}")
        elif e["op"] == "opening":
            words.append(f"cut a web opening in {e['host']} for {e['through']}")
    text = ", then ".join(words)
    return text[0].upper() + text[1:]


def _option(scene: Scene, a: str, b: str, edits: list[dict]) -> dict:
    need = scene.required_clearance(a, b)
    why = (f"Smallest change of this kind that clears {_name(scene, a)} and {_name(scene, b)} with at least "
           f"{need} mm clearance, stays in the ceiling void and hits nothing new (checked by geometry.verify).")
    return {"title": _describe(scene, edits), "edits": edits, "why": why}


# ---------------------------------------------------------------- search

def _search_moves(scene, before, target, el, ok) -> None:
    """Family 1: the shortest single-axis move in each direction."""
    for axis in _axes(el):
        for sign in (1, -1):
            for d in DISTANCES:
                box = _shift(el.box, axis, sign * d)
                if _quick_ok(scene, before, target, {el.id: box}) and ok([move(el.id, axis, sign * d)]):
                    break


def _search_resizes(scene, before, target, el, ok) -> None:
    """Family 2: each lean cross-section, alone or with the shortest dz move up or down."""
    for w, h in _sizes(el):
        resize = {"op": "resize", "element": el.id, "width": w, "height": h}
        resized, violations, _ = geometry.apply_edits(scene, [resize])
        if any(v["code"] != "outside_ceiling_void" for v in violations):
            continue
        box = resized.elements[el.id].box
        if _quick_ok(scene, before, target, {el.id: box}) and ok([resize]):
            continue
        if el.fixed_z:
            continue
        for sign in (1, -1):
            for d in DISTANCES:
                if (_quick_ok(scene, before, target, {el.id: _shift(box, "dz", sign * d)})
                        and ok([resize, move(el.id, "dz", sign * d)])):
                    break


def _search_openings(scene, host, thr, ok) -> None:
    """Family 3: a web opening, alone or after the shortest move that lines the through element up."""
    opening = {"op": "opening", "host": host.id, "through": thr.id}
    if ok([opening]):
        return
    for axis in _axes(thr):
        for sign in (1, -1):
            for d in DISTANCES:
                box = _shift(thr.box, axis, sign * d)
                if box.min[2] < scene.void_bottom or box.max[2] > scene.void_top:
                    break
                if ok([move(thr.id, axis, sign * d), opening]):
                    break


def _search_two_axis(scene, before, target, el, ok) -> None:
    """Family 4 (fallback): the shortest move along two axes at once, one per pair of directions."""
    axes = _axes(el)
    steps = sorted(((i, j) for i in DISTANCES for j in DISTANCES), key=lambda p: (p[0] + p[1], p))
    for n, a1 in enumerate(axes):
        for a2 in axes[n + 1:]:
            for s1 in (1, -1):
                for s2 in (1, -1):
                    for i, j in steps:
                        box = _shift(_shift(el.box, a1, s1 * i), a2, s2 * j)
                        if not _quick_ok(scene, before, target, {el.id: box}):
                            continue
                        e = move(el.id, a1, s1 * i)
                        e[a2] = s2 * j
                        if ok([e]):
                            break


def _family(edits: list[dict]) -> tuple:
    """Options in the same family use the same ops on the same element."""
    ops = tuple(e["op"] for e in edits)
    first = edits[0]
    return ops, first.get("element") or first.get("through")


def _pick(scene: Scene, a: str, b: str, found: list[list[dict]], max_options: int) -> list[dict]:
    """Cheapest first, one per family where possible, then fill up with the next cheapest."""
    ranked = sorted(found, key=lambda edits: (edit_cost(edits), _describe(scene, edits)))
    chosen, families = [], set()
    for edits in ranked:
        if _family(edits) not in families:
            chosen.append(edits)
            families.add(_family(edits))
    chosen.sort(key=lambda edits: (edit_cost(edits), _describe(scene, edits)))
    chosen += [e for e in ranked if e not in chosen]
    return [_option(scene, a, b, edits) for edits in chosen[:max_options]]


def solve(scene: Scene | str, clash_id: str, max_options: int = 3) -> list[dict]:
    """Verified options {title, edits, why} for one clash, best first. [] when no verified fix exists."""
    if isinstance(scene, str):
        scene = load_scene(scene)
    clash = geometry.clash_by_id(scene, clash_id)
    if clash is None:
        return []
    a, b = clash.a, clash.b
    target = geometry.pair(a, b)
    before = {geometry.pair(c.a, c.b) for c in geometry.detect(scene)}
    found: list[list[dict]] = []

    def ok(edits: list[dict]) -> bool:
        if geometry.verify(scene, a, b, edits)["ok"]:
            found.append(edits)
            return True
        return False

    pair_els = [scene.elements[a], scene.elements[b]]
    for el in pair_els:
        if _movable(el):
            _search_moves(scene, before, target, el, ok)
            if el.can_resize:
                _search_resizes(scene, before, target, el, ok)
    for host, thr in ((pair_els[0], pair_els[1]), (pair_els[1], pair_els[0])):
        if host.kind == "beam" and host.openings and _movable(thr):
            _search_openings(scene, host, thr, ok)
    if not found:
        for el in pair_els:
            if _movable(el):
                _search_two_axis(scene, before, target, el, ok)
    return _pick(scene, a, b, found, max_options)


def has_fix(scene: Scene | str, clash_id: str) -> bool:
    """True if the solver finds at least one verified fix for the clash."""
    return bool(solve(scene, clash_id, max_options=1))


def main(argv: list[str]) -> int:
    if not argv or argv[0] in ("-h", "--help"):
        print("usage: uv run python evals/solver.py SCENE [CLASH_ID]")
        return 0 if argv else 2
    scene = load_scene(argv[0])
    clashes = geometry.detect(scene)
    ids = argv[1:] or [c.id for c in clashes]
    print(f"{scene.id}: {scene.title} ({len(clashes)} clash{'es' if len(clashes) != 1 else ''})")
    for clash_id in ids:
        c = geometry.clash_by_id(scene, clash_id)
        if c is None:
            print(f"  {clash_id}: no such clash")
            continue
        t0 = time.perf_counter()
        options = solve(scene, clash_id)
        ms = int((time.perf_counter() - t0) * 1000)
        print(f"  {c.id} {c.kind}: {_name(scene, c.a)} vs {_name(scene, c.b)} "
              f"(gap {c.gap_mm} mm, need {c.required_mm} mm) -> {len(options)} option(s) in {ms} ms")
        for n, opt in enumerate(options, start=1):
            print(f"    {n}. [cost {edit_cost(opt['edits'])}] {opt['title']}")
            print(f"       edits: {opt['edits']}")
        if not options:
            print("    no verified fix (structural engineer or designer decides)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
