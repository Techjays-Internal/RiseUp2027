"""A whole building (parking to roof) as one scene per storey.

The building is a scene dict with "storeys" (checked by importers.finish) whose elements each name their storey.
split_building cuts it into ordinary single-storey scenes: each storey's own elements, plus any riser (axis z) from
another storey that passes through its void, checked in that storey's void; everything else in the building is drawn
around it as context.
"""
from __future__ import annotations

import copy

from . import MAX_CONTEXT, MAX_NAME, clean_text

ELEMENT_CONTEXT = ("service", "structure")


def _axis(e: dict) -> str:
    return e.get("axis") or ("z" if e.get("kind") == "column" else "x")


def _crosses(e: dict, void: dict) -> bool:
    return e["box"]["min"][2] < void["top"] and e["box"]["max"][2] > void["bottom"]


def _beyond(e: dict, void: dict) -> bool:
    """Runs on past this storey's ceiling void, below or above it (a riser serving other floors)."""
    return e["box"]["min"][2] < void["bottom"] or e["box"]["max"][2] > void["top"]


def _as_context(e: dict) -> dict:
    return {"kind": "structure" if e["system"] == "structure" else "service", "system": e["system"],
            "element_kind": e["kind"], "axis": _axis(e), "name": e.get("name", e["id"]),
            "box": {"min": list(e["box"]["min"]), "max": list(e["box"]["max"])}, "storey": e.get("storey")}


def _title(building: str, storey: str) -> str:
    storey = storey[:60]
    sep = " · "
    return (building[:MAX_NAME - len(sep) - len(storey)] + sep + storey) if building else storey[:MAX_NAME]


def split_building(scene: dict) -> list[dict]:
    """One entry per storey, in the order given:
    {"storey": id, "storey_name": name, "elevation": mm | None, "scene": single-storey scene dict}.

    The single scene is in the normal format: title "<building title> · <storey name>", the storey's void, its elements
    plus risers from other storeys crossing its void (ids kept), the building's clearance and clash settings, and
    context = the building's own context items + every element not in this slice (nearest storeys first), capped.
    """
    storeys = scene.get("storeys") or []
    elements = scene.get("elements") or []
    title = clean_text(scene.get("title") or "", MAX_NAME)
    base_id = scene.get("id") or "UPLOAD"
    position = {s["id"]: i for i, s in enumerate(storeys)}
    architecture = [c for c in scene.get("context") or [] if c.get("kind") not in ELEMENT_CONTEXT]
    element_context = [c for c in scene.get("context") or [] if c.get("kind") in ELEMENT_CONTEXT]
    out = []
    for i, st in enumerate(storeys):
        sid, void = st["id"], st["void"]
        in_slice = [e for e in elements if e.get("storey") == sid
                    or (_axis(e) == "z" and _crosses(e, void))]
        in_slice = copy.deepcopy(in_slice)
        for e in in_slice:  # a riser running on through other floors can't be moved from one floor's scene
            if _axis(e) == "z" and e.get("system") != "structure" and _beyond(e, void):
                e["movable"] = False
        ids = {e["id"] for e in in_slice}
        others = sorted((e for e in elements if e["id"] not in ids),
                        key=lambda e: abs(position.get(e.get("storey"), len(storeys)) - i))  # stable: file order kept
        context = copy.deepcopy(architecture + element_context) + [_as_context(e) for e in others]
        single = {
            "id": f"{base_id}-{sid}",
            "title": _title(title, st.get("name") or sid),
            "description": scene.get("description") or "",
            "void": dict(void),
            "default_clearance_mm": scene.get("default_clearance_mm", 25),
            "clearance_rules": dict(scene.get("clearance_rules") or {}),
            "elements": copy.deepcopy(in_slice),
            "context": context[:MAX_CONTEXT],
        }
        if scene.get("clash_settings"):
            single["clash_settings"] = copy.deepcopy(scene["clash_settings"])
        if scene.get("origin_shift_mm"):
            single["origin_shift_mm"] = list(scene["origin_shift_mm"])
        out.append({"storey": sid, "storey_name": st.get("name") or sid, "elevation": st.get("elevation"),
                    "scene": single})
    return out
