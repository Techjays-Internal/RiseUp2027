"""Geometry: clash detection, edits and verification (docs/DESIGN.md §4-6).

Luna suggests fixes; this module checks them. Nothing here calls an LLM.
"""
from __future__ import annotations

import difflib
import math
from dataclasses import dataclass

from .scene import AXES, Box, Scene

MIN_AREA_RATIO = 0.95
MAX_ASPECT = 4.0
MAX_SHIFT_MM = 1500  # a service may shift at most this far on any axis; bigger moves are a re-route, not a fix


@dataclass
class Clash:
    id: str
    a: str
    b: str
    kind: str  # "hard" | "clearance"
    gap_mm: int
    overlap_mm: list[int] | None
    required_mm: int

    def to_dict(self) -> dict:
        return {"id": self.id, "a": self.a, "b": self.b, "kind": self.kind, "gap_mm": self.gap_mm,
                "overlap_mm": self.overlap_mm, "required_mm": self.required_mm}


def pair(a: str, b: str) -> tuple[str, str]:
    return (a, b) if a <= b else (b, a)


def overlap(a: Box, b: Box) -> list[int] | None:
    """Overlap extent per axis if the boxes overlap with positive extent on all three axes."""
    ext = [min(a.max[i], b.max[i]) - max(a.min[i], b.min[i]) for i in range(3)]
    return ext if all(e > 0 for e in ext) else None


def gap(a: Box, b: Box) -> int:
    """Euclidean distance between two boxes (0 when they touch or overlap), rounded down to whole mm."""
    d = [max(0, b.min[i] - a.max[i], a.min[i] - b.max[i]) for i in range(3)]
    return int(math.floor(math.sqrt(sum(v * v for v in d))))


CONNECTION_MM = 150  # same-system pieces meeting within this distance of a run's end are a joint, not a clash


def _end_connection(ea, eb) -> bool:
    """True when two touching pieces of the same system meet at the end of one of them (a joint or a branch)."""
    for e, other in ((ea, eb), (eb, ea)):
        ax = AXES[e.axis]
        lo, hi = max(e.box.min[ax], other.box.min[ax]), min(e.box.max[ax], other.box.max[ax])
        if hi <= e.box.min[ax] + CONNECTION_MM or lo >= e.box.max[ax] - CONNECTION_MM:
            return True
    return False


def ignored(scene: Scene, a: str, b: str) -> bool:
    """Pairs a scene's clash settings say not to check (uploaded models only; the test scenes set none)."""
    ea, eb = scene.elements[a], scene.elements[b]
    if scene.ignore_system_pairs and "|".join(sorted((ea.system, eb.system))) in scene.ignore_system_pairs:
        return True
    if scene.ignore_connections and ea.system == eb.system and gap(ea.box, eb.box) == 0 and _end_connection(ea, eb):
        return True
    return False


def check_pair(scene: Scene, a: str, b: str) -> tuple[str, int, list[int] | None] | None:
    """Return (kind, gap, overlap) if a and b clash, else None."""
    if pair(a, b) in scene.openings_applied or ignored(scene, a, b):
        return None
    ea, eb = scene.elements[a], scene.elements[b]
    ov = overlap(ea.box, eb.box)
    if ov:
        return "hard", 0, ov
    g = gap(ea.box, eb.box)
    if g < scene.required_clearance(a, b):
        return "clearance", g, None
    return None


def detect(scene: Scene) -> list[Clash]:
    """Every clash, numbered C1.. in (a, b) id order. A sweep along x skips pairs too far apart to clash."""
    reach = max([scene.default_clearance_mm, *scene.clearance_rules.values()])
    els = sorted(scene.elements.values(), key=lambda e: e.box.min[0])
    pairs: list[tuple[str, str]] = []
    for i, ea in enumerate(els):
        limit = ea.box.max[0] + reach
        for eb in els[i + 1:]:
            if eb.box.min[0] > limit:
                break
            pairs.append(pair(ea.id, eb.id))
    found: list[Clash] = []
    for a, b in sorted(pairs):
        hit = check_pair(scene, a, b)
        if hit:
            kind, g, ov = hit
            found.append(Clash("", a, b, kind, g, ov, scene.required_clearance(a, b)))
    for n, c in enumerate(found, start=1):
        c.id = f"C{n}"
    return found


def clash_by_id(scene: Scene, clash_id: str) -> Clash | None:
    return next((c for c in detect(scene) if c.id == clash_id), None)


# ---------------------------------------------------------------- edits

def _v(code: str, element: str, detail: str) -> dict:
    return {"code": code, "element": element, "detail": detail}


EDIT_OPS = ("move", "resize", "opening")
# Words models use for an op that difflib would not match ("shift" is not close to "move").
OP_SYNONYMS = {"shift": "move", "translate": "move", "offset": "move", "lower": "move", "raise": "move",
               "drop": "move", "lift": "move", "displace": "move", "relocate": "move", "reroute": "move",
               "nudge": "move", "scale": "resize", "shrink": "resize", "reshape": "resize", "resize_section": "resize",
               "hole": "opening", "sleeve": "opening", "penetration": "opening", "web_opening": "opening",
               "core": "opening", "cut": "opening"}


def suggest_op(op) -> str | None:
    """The allowed op closest to `op`, or None."""
    if not isinstance(op, str) or not op:
        return None
    low = op.strip().lower()
    if low in EDIT_OPS:
        return low
    if low in OP_SYNONYMS:
        return OP_SYNONYMS[low]
    hit = difflib.get_close_matches(low, EDIT_OPS, n=1, cutoff=0.6)
    return hit[0] if hit else None


def suggest_element(scene: Scene, el_id) -> str | None:
    """The element id closest to `el_id` (by id, case-insensitively, or by a word of its name), or None."""
    if not isinstance(el_id, str) or not el_id.strip():
        return None
    ids = list(scene.elements)
    want = el_id.strip()
    for i in ids:
        if i.lower() == want.lower():
            return i
    hit = difflib.get_close_matches(want, ids, n=1, cutoff=0.5) or difflib.get_close_matches(
        want.upper(), [i.upper() for i in ids], n=1, cutoff=0.5)
    if hit:
        return next(i for i in ids if i.upper() == hit[0].upper())
    low = want.lower()
    named = [e.id for e in scene.elements.values() if len(low) >= 3 and low in e.name.lower()]
    return named[0] if len(named) == 1 else None


def _no_such_element(scene: Scene, el_id) -> str:
    guess = suggest_element(scene, el_id)
    return "no such element" + (f"; did you mean {guess!r}?" if guess else "; use an id from inspect_clash")


def _int(edit: dict, key: str) -> int:
    v = edit.get(key, 0)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or (isinstance(v, float) and not v.is_integer()):
        raise ValueError(f"{key} must be a whole number of mm, got {v!r}")
    return int(v)


def _apply_move(s: Scene, e: dict, out: list[dict], edited: set[str]) -> None:
    el_id = e.get("element")
    el = s.elements.get(el_id)
    if el is None:
        out.append(_v("unknown_element", str(el_id), _no_such_element(s, el_id)))
        return
    dx, dy, dz = _int(e, "dx"), _int(e, "dy"), _int(e, "dz")
    if el.system == "structure":
        out.append(_v("structure_cannot_move", el.id, f"{el.name} is structure and is never moved"))
        return
    if not el.movable:
        through = el.axis == "z" and (el.box.min[2] < s.void_bottom or el.box.max[2] > s.void_top)
        out.append(_v("not_movable", el.id, f"{el.name} runs on through other floors, so it can't be moved from this "
                      "floor alone" if through else f"{el.name} is marked as not movable"))
        return
    if el.fixed_z and dz != 0:
        out.append(_v("fixed_level", el.id, f"{el.name} must keep its level (dz must be 0, got {dz})"))
        return
    el.box = el.box.moved(dx, dy, dz)
    edited.add(el.id)


def _apply_resize(s: Scene, base: Scene, e: dict, out: list[dict], edited: set[str]) -> None:
    el_id = e.get("element")
    el = s.elements.get(el_id)
    if el is None:
        out.append(_v("unknown_element", str(el_id), _no_such_element(s, el_id)))
        return
    if el.system == "structure" or not el.movable:
        out.append(_v("structure_cannot_move" if el.system == "structure" else "not_movable", el.id,
                      f"{el.name} cannot be changed"))
        return
    if not el.can_resize:
        out.append(_v("cannot_resize", el.id, f"{el.name} cannot be resized (only ducts and trays marked can_resize)"))
        return
    w, h = _int(e, "width"), _int(e, "height")
    if w <= 0 or h <= 0:
        raise ValueError("width and height must be positive")
    ow, oh = base.elements[el.id].cross_section()
    if w * h < MIN_AREA_RATIO * ow * oh:
        out.append(_v("area_too_small", el.id,
                      f"{w}x{h} = {w * h} mm² is under {int(MIN_AREA_RATIO * 100)}% of the original {ow}x{oh} = {ow * oh} mm²"))
        return
    if max(w, h) / min(w, h) > MAX_ASPECT:
        out.append(_v("aspect_ratio", el.id, f"{w}x{h} is flatter than {MAX_ASPECT:g}:1"))
        return
    b = el.box
    across = 1 if el.axis == "x" else 0  # horizontal axis across the run
    centre = (b.min[across] + b.max[across]) / 2
    new_min, new_max = list(b.min), list(b.max)
    new_min[across] = int(round(centre - w / 2))
    new_max[across] = new_min[across] + w
    new_max[2] = b.min[2] + h  # bottom stays fixed
    el.box = Box(new_min, new_max)
    edited.add(el.id)


SERVICE_KINDS = {"duct", "pipe", "gravity_pipe", "tray", "sprinkler_main"}


def _request_opening(s: Scene, e: dict, out: list[dict], pending: list[tuple[str, str]]) -> None:
    """Record an opening request. It is checked at the end of apply_edits, against the final positions."""
    host_id, thr_id = e.get("host"), e.get("through")
    host, thr = s.elements.get(host_id), s.elements.get(thr_id)
    if host is None or thr is None:
        bad = host_id if host is None else thr_id
        out.append(_v("unknown_element", str(bad), _no_such_element(s, bad)))
        return
    if (host.id, thr.id) not in pending:
        pending.append((host.id, thr.id))


def _check_opening(s: Scene, host_id: str, thr_id: str) -> dict | None:
    """Return a violation if a web opening for thr through host is not allowed with the boxes as they are now."""
    host, thr = s.elements[host_id], s.elements[thr_id]
    if thr.system == "structure" or thr.kind not in SERVICE_KINDS:
        return _v("opening_not_allowed", thr.id, f"only services (ducts, pipes, trays, sprinkler mains) may pass through a web opening, not {thr.name}")
    if host.kind != "beam" or host.openings is None:
        return _v("opening_not_allowed", host.id, f"{host.name} does not allow web openings")
    if thr.axis == host.axis or thr.axis == "z":
        return _v("opening_not_crossing", thr.id, f"{thr.name} does not run across {host.name}")
    size = max(thr.cross_section())
    if size > host.openings.max_size_mm:
        return _v("opening_too_big", thr.id, f"{thr.name} is {size} mm; the largest opening allowed is {host.openings.max_size_mm} mm")
    ax = AXES[host.axis]
    z0, z1 = host.openings.zone
    if thr.box.min[ax] < z0 or thr.box.max[ax] > z1:
        return _v("opening_outside_zone", thr.id,
                  f"{thr.name} crosses at {thr.box.min[ax]}-{thr.box.max[ax]} along the beam; openings are allowed only within {z0}-{z1}")
    depth = host.box.max[2] - host.box.min[2]
    band = (host.box.min[2] + depth // 4, host.box.max[2] - depth // 4)
    if thr.box.min[2] < band[0] or thr.box.max[2] > band[1]:
        return _v("opening_not_in_middle_band", thr.id,
                  f"{thr.name} spans z {thr.box.min[2]}-{thr.box.max[2]}; an opening must sit within the middle band z {band[0]}-{band[1]}")
    return None


def apply_edits(scene: Scene, edits: list[dict]) -> tuple[Scene, list[dict], set[str]]:
    """Apply edits to a copy. Returns (new_scene, violations, edited_element_ids).

    Openings are checked last, against the final positions, so moving an element after asking for an opening
    cannot keep an opening that no longer fits.
    """
    s = scene.copy()
    out: list[dict] = []
    edited: set[str] = set()
    pending: list[tuple[str, str]] = []
    if not isinstance(edits, list) or not edits:
        return s, [_v("bad_edit", "-", "edits must be a non-empty list")], edited
    for e in edits:
        try:
            op = e.get("op") if isinstance(e, dict) else None
            if op == "move":
                _apply_move(s, e, out, edited)
            elif op == "resize":
                _apply_resize(s, scene, e, out, edited)
            elif op == "opening":
                _request_opening(s, e, out, pending)
            else:
                guess = suggest_op(op)
                if op is None and isinstance(e, dict):
                    keys = [k for k in ("type", "action", "kind", "operation") if k in e]
                    detail = (f"edit has no 'op' key (found {keys[0]!r}; the key must be called 'op'); "
                              if keys else "edit has no 'op' key; ")
                    guess = guess or (suggest_op(e[keys[0]]) if keys else None)
                else:
                    detail = f"unknown edit op {op!r}; "
                detail += "allowed ops: move, resize, opening" + (f"; did you mean {guess!r}?" if guess else "")
                out.append(_v("unknown_op", "-", detail))
        except (ValueError, TypeError, AttributeError) as ex:
            out.append(_v("bad_edit", str(e.get("element") or e.get("through") or "-") if isinstance(e, dict) else "-", str(ex)))
    for host_id, thr_id in pending:
        problem = _check_opening(s, host_id, thr_id)
        if problem:
            out.append(problem)
        else:
            s.openings_applied.add(pair(host_id, thr_id))
            edited.add(thr_id)
    for el_id in sorted(edited):
        el = s.elements[el_id]
        before = scene.elements[el_id].box
        shift = max(abs(el.box.min[i] - before.min[i]) for i in range(3))
        if shift > MAX_SHIFT_MM:
            out.append(_v("move_too_far", el_id,
                          f"{el.name} would shift {shift} mm; at most {MAX_SHIFT_MM} mm on any axis (a bigger move is a re-route for the designer)"))
        if el.system != "structure" and (el.box.min[2] < s.void_bottom or el.box.max[2] > s.void_top):
            out.append(_v("outside_ceiling_void", el_id,
                          f"{el.name} spans z {el.box.min[2]}-{el.box.max[2]}; the ceiling void is {s.void_bottom}-{s.void_top}"))
    return s, out, edited


# ---------------------------------------------------------------- verify

def verify(scene: Scene, a: str, b: str, edits: list[dict]) -> dict:
    if a not in scene.elements or b not in scene.elements:
        return {"ok": False, "target_resolved": False, "violations": [_v("unknown_element", f"{a}/{b}", "no such element")],
                "new_clashes": [], "summary": "Unknown element in the clash."}
    before = {pair(c.a, c.b) for c in detect(scene)}
    after_scene, violations, edited = apply_edits(scene, edits)
    target_resolved = check_pair(after_scene, a, b) is None
    new: list[dict] = []
    for c in detect(after_scene):
        p = pair(c.a, c.b)
        if p in before or p == pair(a, b):
            continue
        if c.a in edited or c.b in edited:
            new.append({"a": c.a, "b": c.b, "kind": c.kind, "gap_mm": c.gap_mm, "required_mm": c.required_mm,
                        "a_name": after_scene.elements[c.a].name, "b_name": after_scene.elements[c.b].name})
    ok = target_resolved and not violations and not new
    return {"ok": ok, "target_resolved": target_resolved, "violations": violations, "new_clashes": new,
            "summary": _summary(after_scene, a, b, ok, target_resolved, violations, new)}


def _summary(s: Scene, a: str, b: str, ok: bool, resolved: bool, violations: list[dict], new: list[dict]) -> str:
    na, nb = s.elements[a].name, s.elements[b].name
    if ok:
        return f"Verified: {na} and {nb} no longer clash, clearance is kept and nothing new is hit."
    parts = []
    if violations:
        parts.append("breaks a rule: " + "; ".join(f"{v['code']} ({v['detail']})" for v in violations))
    if not resolved:
        hit = check_pair(s, a, b)
        if hit:
            kind, g, _ = hit
            need = s.required_clearance(a, b)
            parts.append(f"{na} and {nb} still clash ({kind}{'' if kind == 'hard' else f', gap {g} mm < {need} mm'})")
    if new:
        parts.append("creates new clashes: " + "; ".join(f"{c['a_name']} vs {c['b_name']} ({c['kind']}, gap {c['gap_mm']} mm)" for c in new))
    return "Not verified: " + " | ".join(parts) + "."
