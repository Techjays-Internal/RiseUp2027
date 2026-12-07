"""Luna's own scene JSON (the format in scenes/*.json)."""
from __future__ import annotations

import json

from . import ImportFailed, Imported


def parse_json(text: str) -> Imported:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as ex:
        raise ImportFailed(f"The JSON is not valid (line {ex.lineno}, column {ex.colno}): {ex.msg}.") from None
    if not isinstance(data, dict) or not isinstance(data.get("elements"), list):
        raise ImportFailed('The JSON must be an object with an "elements" list (see scenes/S01.json).')
    # a building also has "storeys" and a "storey" on every element (kept as they are; importers.finish checks them)
    keep = ("title", "description", "void", "default_clearance_mm", "clearance_rules", "clash_settings", "elements",
            "context", "storeys")
    scene = {k: data[k] for k in keep if k in data}
    if not all(isinstance(e, dict) for e in scene["elements"]):
        raise ImportFailed('Every item in "elements" must be an object.')
    if "storeys" in scene and not isinstance(scene["storeys"], list):
        raise ImportFailed('"storeys" must be a list of {"id", "name", "elevation", "void": {"bottom", "top"}}.')
    if "void" in scene and not (isinstance(scene["void"], dict) and {"bottom", "top"} <= scene["void"].keys()):
        raise ImportFailed('"void" must be {"bottom": mm, "top": mm}.')
    return Imported(scene=scene, warnings=[], source="json")
