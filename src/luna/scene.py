"""Scene model: elements as axis-aligned boxes in a ceiling void (docs/DESIGN.md §2-3)."""
from __future__ import annotations

import copy
import json
import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCENES_DIR = ROOT / "scenes"

SYSTEMS = {"structure", "hvac", "plumbing", "drainage", "fire", "electrical"}
KINDS = {"beam", "column", "duct", "pipe", "gravity_pipe", "tray", "sprinkler_main"}
AXES = {"x": 0, "y": 1, "z": 2}


@dataclass
class Box:
    min: list[int]
    max: list[int]

    def size(self) -> list[int]:
        return [self.max[i] - self.min[i] for i in range(3)]

    def moved(self, dx: int, dy: int, dz: int) -> "Box":
        d = (dx, dy, dz)
        return Box([self.min[i] + d[i] for i in range(3)], [self.max[i] + d[i] for i in range(3)])

    def to_dict(self) -> dict:
        return {"min": list(self.min), "max": list(self.max)}


@dataclass
class Openings:
    max_size_mm: int
    zone: list[int]  # [start, end] along the host beam's axis, absolute mm


@dataclass
class Element:
    id: str
    name: str
    system: str
    kind: str
    axis: str
    box: Box
    movable: bool = True
    fixed_z: bool = False
    can_resize: bool = False
    openings: Openings | None = None

    def cross_section(self) -> tuple[int, int]:
        """(width, height) across the run. For columns (axis z) width/height are the x and y sizes."""
        sx, sy, sz = self.box.size()
        if self.axis == "x":
            return sy, sz
        if self.axis == "y":
            return sx, sz
        return sx, sy

    def to_dict(self) -> dict:
        d = {
            "id": self.id, "name": self.name, "system": self.system, "kind": self.kind, "axis": self.axis,
            "box": self.box.to_dict(), "movable": self.movable, "fixed_z": self.fixed_z,
            "can_resize": self.can_resize,
        }
        w, h = self.cross_section()
        d["cross_section_mm"] = {"width": w, "height": h}
        if self.openings:
            d["openings"] = {"max_size_mm": self.openings.max_size_mm, "zone": list(self.openings.zone)}
        return d


@dataclass
class Scene:
    id: str
    title: str
    description: str
    void_bottom: int
    void_top: int
    default_clearance_mm: int
    clearance_rules: dict[str, int]
    elements: dict[str, Element]
    openings_applied: set[tuple[str, str]] = field(default_factory=set)
    # Clash settings for uploaded models: system pairs not checked ("structure|structure") and same-system joints.
    ignore_system_pairs: frozenset[str] = frozenset()
    ignore_connections: bool = False

    def required_clearance(self, a: str, b: str) -> int:
        sa, sb = self.elements[a].system, self.elements[b].system
        key = "|".join(sorted((sa, sb)))
        return max(self.default_clearance_mm, int(self.clearance_rules.get(key, 0)))

    def copy(self) -> "Scene":
        return copy.deepcopy(self)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "title": self.title, "description": self.description,
            "void": {"bottom": self.void_bottom, "top": self.void_top},
            "default_clearance_mm": self.default_clearance_mm, "clearance_rules": dict(self.clearance_rules),
            "elements": [e.to_dict() for e in self.elements.values()],
            "openings_applied": [list(p) for p in sorted(self.openings_applied)],
            **({"clash_settings": {"ignore_system_pairs": sorted(self.ignore_system_pairs),
                                   "ignore_connections": self.ignore_connections}}
               if self.ignore_system_pairs or self.ignore_connections else {}),
        }


def _element(d: dict) -> Element:
    system, kind = d["system"], d["kind"]
    if system not in SYSTEMS:
        raise ValueError(f"element {d.get('id')}: unknown system {system!r}")
    if kind not in KINDS:
        raise ValueError(f"element {d.get('id')}: unknown kind {kind!r}")
    axis = d.get("axis", "z" if kind == "column" else "x")
    if axis not in AXES:
        raise ValueError(f"element {d.get('id')}: unknown axis {axis!r}")
    box = Box([int(v) for v in d["box"]["min"]], [int(v) for v in d["box"]["max"]])
    if any(box.max[i] <= box.min[i] for i in range(3)):
        raise ValueError(f"element {d['id']}: box max must be greater than min on every axis")
    is_structure = system == "structure"
    op = d.get("openings")
    return Element(
        id=d["id"], name=d.get("name", d["id"]), system=system, kind=kind, axis=axis, box=box,
        movable=False if is_structure else bool(d.get("movable", True)),
        fixed_z=bool(d.get("fixed_z", kind == "gravity_pipe")),
        can_resize=bool(d.get("can_resize", False)) and kind in {"duct", "tray"},
        openings=Openings(int(op["max_size_mm"]), [int(op["zone"][0]), int(op["zone"][1])]) if op and kind == "beam" else None,
    )


def scene_from_dict(data: dict) -> Scene:
    elements: dict[str, Element] = {}
    for d in data["elements"]:
        e = _element(d)
        if e.id in elements:
            raise ValueError(f"duplicate element id {e.id}")
        elements[e.id] = e
    return Scene(
        id=data["id"], title=data.get("title", data["id"]), description=data.get("description", ""),
        void_bottom=int(data["void"]["bottom"]), void_top=int(data["void"]["top"]),
        default_clearance_mm=int(data.get("default_clearance_mm", 25)),
        clearance_rules={k: int(v) for k, v in data.get("clearance_rules", {}).items()},
        elements=elements,
        ignore_system_pairs=frozenset(
            "|".join(sorted(p.split("|"))) for p in (data.get("clash_settings") or {}).get("ignore_system_pairs", [])
            if isinstance(p, str) and p.count("|") == 1),
        ignore_connections=bool((data.get("clash_settings") or {}).get("ignore_connections", False)),
    )


def uploads_dir() -> Path:
    """Where uploaded models are kept as scene JSON (U01.json, ...). Not in git."""
    return Path(os.getenv("LUNA_UPLOADS_DIR", str(ROOT / "uploads")))


def load_scene(scene: str | Path) -> Scene:
    """Load by id ('S01' from scenes/, 'U01' from the uploads folder), or by path."""
    p = Path(scene)
    if not p.suffix:
        p = SCENES_DIR / f"{scene}.json"
        if not p.exists() and (uploads_dir() / f"{scene}.json").exists():
            p = uploads_dir() / f"{scene}.json"
    return scene_from_dict(json.loads(p.read_text()))


def list_scene_ids() -> list[str]:
    """The test scenes in scenes/ (the evals use these)."""
    return sorted(p.stem for p in SCENES_DIR.glob("*.json"))


def list_upload_ids() -> list[str]:
    d = uploads_dir()
    return sorted(p.stem for p in d.glob("U*.json")) if d.is_dir() else []
