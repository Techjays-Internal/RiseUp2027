"""Turn an uploaded file (CSV, JSON, IFC or PDF) into a Luna scene. Clashes are then found by geometry.detect.

A file may also hold a whole building: a scene with "storeys" whose elements each name their storey. Such a scene is
checked storey by storey here and cut into one scene per storey by building.split_building.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePath

from ..scene import AXES, KINDS, SYSTEMS, scene_from_dict

MAX_ELEMENTS = 3000            # per scene (per storey for a building)
MAX_BUILDING_ELEMENTS = 20000  # a whole building, all storeys together
MAX_STOREYS = 100
MAX_BYTES = {"csv": 5_000_000, "json": 5_000_000, "pdf": 20_000_000, "ifc": 60_000_000}
ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,40}$")
STOREY_ID_RE = re.compile(r"^[A-Za-z0-9]{1,6}$")
MAX_NAME = 120
MAX_TEXT = 500
MAX_COORD = 10_000_000  # 10 km in mm: anything bigger is a unit mistake
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class ImportFailed(ValueError):
    """The file could not be turned into a scene. The message is shown to the user, so it says what to fix."""


@dataclass
class Imported:
    scene: dict
    warnings: list[str] = field(default_factory=list)
    source: str = ""


def source_of(filename: str) -> str:
    ext = PurePath(filename or "").suffix.lower().lstrip(".")
    if ext not in MAX_BYTES:
        raise ImportFailed(f"Unsupported file type '.{ext}'. Upload a .csv, .json, .ifc or .pdf file.")
    return ext


def clean_text(value, limit: int = MAX_TEXT) -> str:
    """Plain one-line text: control characters removed, trimmed, cut to `limit`."""
    return _CONTROL.sub(" ", str(value if value is not None else "")).strip()[:limit]


def finish(scene: dict, warnings: list[str], source: str) -> Imported:
    """Common checks for every importer: limits, ids, names, coordinates, void; then the scene model's own validation.

    A building (a scene with "storeys") is checked storey by storey: every element names one of the storeys, each
    storey has its own void, and each storey's elements must make a valid scene on their own.
    """
    elements = scene.get("elements") or []
    if not elements:
        raise ImportFailed("The file has no elements Luna can use (beams, columns, ducts, pipes, trays).")
    storeys = _clean_storeys(scene.get("storeys"))
    if storeys:
        scene["storeys"] = storeys
    else:
        scene.pop("storeys", None)
    limit = MAX_BUILDING_ELEMENTS if storeys else MAX_ELEMENTS
    if len(elements) > limit:
        raise ImportFailed(f"The file has {len(elements)} elements; Luna takes up to {limit}"
                           f"{' in one building' if storeys else ''}. Split the model by area or level.")
    storey_ids = {s["id"] for s in storeys}
    seen: set[str] = set()
    for n, e in enumerate(elements, start=1):
        if not isinstance(e, dict):
            raise ImportFailed(f"element {n}: must be an object with id, name, system, kind and box.")
        where = f"element {n}" + (f" ({e.get('id')})" if e.get("id") else "")
        eid = str(e.get("id", ""))
        if not ID_RE.match(eid):
            raise ImportFailed(f"{where}: id must be 1-40 letters, digits, '.', '_' or '-'.")
        if eid in seen:
            raise ImportFailed(f"{where}: id {eid} is used twice.")
        seen.add(eid)
        e["name"] = clean_text(e.get("name") or eid, MAX_NAME)
        if e.get("system") not in SYSTEMS:
            raise ImportFailed(f"{where}: system must be one of {', '.join(sorted(SYSTEMS))}.")
        if e.get("kind") not in KINDS:
            raise ImportFailed(f"{where}: kind must be one of {', '.join(sorted(KINDS))}.")
        box = e.get("box") or {}
        try:
            lo, hi = [int(round(float(v))) for v in box["min"]], [int(round(float(v))) for v in box["max"]]
        except (KeyError, TypeError, ValueError):
            raise ImportFailed(f"{where}: box needs min and max as three numbers each (mm).") from None
        if len(lo) != 3 or len(hi) != 3:
            raise ImportFailed(f"{where}: box min and max need three numbers each (x, y, z in mm).")
        if any(abs(v) > MAX_COORD for v in lo + hi):
            raise ImportFailed(f"{where}: a coordinate is over 10 km. Are the units mm?")
        for i, axis in enumerate("xyz"):
            if hi[i] <= lo[i]:
                raise ImportFailed(f"{where}: max_{axis} must be greater than min_{axis}.")
        e["box"] = {"min": lo, "max": hi}
        if storeys:
            sid = clean_text(e.get("storey") if e.get("storey") is not None else "", 20)
            if not sid:
                raise ImportFailed(f"{where}: every element of a building needs a storey (one of {_some_ids(storeys)}).")
            if sid not in storey_ids:
                raise ImportFailed(f"{where}: storey {sid} is not one of the building's storeys ({_some_ids(storeys)}).")
            e["storey"] = sid
    if storeys:
        _check_storeys(scene, storeys, warnings)
        storey_ids = {s["id"] for s in scene["storeys"]}
    if not storeys or scene.get("void"):  # a building needs no overall void: each storey has its own
        void = scene.get("void") or {}
        if "bottom" not in void or "top" not in void:
            services = [e for e in elements if e["system"] != "structure"] or elements
            bottom = min(e["box"]["min"][2] for e in services)
            top = max(e["box"]["max"][2] for e in elements)
            scene["void"] = {"bottom": bottom, "top": top}
            warnings.append(f"No ceiling void was given, so Luna used {bottom}-{top} mm (the lowest service to the highest element).")
        elif int(scene["void"]["bottom"]) >= int(scene["void"]["top"]):
            raise ImportFailed("The void bottom must be below the void top.")
    if "clash_settings" in scene:
        settings = _clean_clash_settings(scene["clash_settings"])
        if settings is None:
            del scene["clash_settings"]
        else:
            scene["clash_settings"] = settings
    scene["context"] = _clean_context(scene.get("context"), warnings, storey_ids)
    scene["title"] = clean_text(scene.get("title") or "Uploaded model", MAX_NAME)
    scene["description"] = clean_text(scene.get("description") or "")
    scene["id"] = "UPLOAD"
    try:
        if storeys:
            for st in scene["storeys"]:
                scene_from_dict(_storey_slice(scene, st))
        else:
            scene_from_dict(scene)
    except (KeyError, TypeError, ValueError, AttributeError) as ex:
        raise ImportFailed(f"The scene is not valid: {ex}") from None
    return Imported(scene=scene, warnings=warnings, source=source)


def _some_ids(storeys: list[dict], limit: int = 12) -> str:
    ids = [s["id"] for s in storeys]
    return ", ".join(ids[:limit]) + (f" and {len(ids) - limit} more" if len(ids) > limit else "")


def _clean_storeys(raw) -> list[dict]:
    """The building's storeys, checked: id (1-6 letters or digits, unique), name, void {bottom < top}, elevation."""
    if raw is None or raw == []:
        return []
    if not isinstance(raw, list):
        raise ImportFailed('"storeys" must be a list of {"id", "name", "elevation", "void": {"bottom", "top"}}.')
    if len(raw) > MAX_STOREYS:
        raise ImportFailed(f"The building has {len(raw)} storeys; Luna takes up to {MAX_STOREYS}.")
    out: list[dict] = []
    seen: set[str] = set()
    for n, s in enumerate(raw, start=1):
        if not isinstance(s, dict):
            raise ImportFailed(f"storey {n}: must be an object with id, name and void.")
        sid = clean_text(s.get("id") if s.get("id") is not None else "", 20)
        where = f"storey {n}" + (f" ({sid})" if sid else "")
        if not STOREY_ID_RE.match(sid):
            raise ImportFailed(f"{where}: id must be 1-6 letters or digits (like B1, G, L12 or RF).")
        if sid in seen:
            raise ImportFailed(f"{where}: storey id {sid} is used twice.")
        seen.add(sid)
        void = s.get("void")
        try:
            bottom, top = int(round(float(void["bottom"]))), int(round(float(void["top"])))
        except (KeyError, TypeError, ValueError):
            raise ImportFailed(f'{where}: void must be {{"bottom": mm, "top": mm}} (the ceiling void of that storey).') from None
        if abs(bottom) > MAX_COORD or abs(top) > MAX_COORD:
            raise ImportFailed(f"{where}: the void is over 10 km from the origin. Are the units mm?")
        if bottom >= top:
            raise ImportFailed(f"{where}: the void bottom must be below the void top.")
        d = {"id": sid, "name": clean_text(s.get("name") or "", MAX_NAME) or sid, "void": {"bottom": bottom, "top": top}}
        elevation = s.get("elevation")
        if elevation is not None and elevation != "":
            try:
                d["elevation"] = int(round(float(elevation)))
            except (TypeError, ValueError):
                raise ImportFailed(f"{where}: elevation must be a number in mm.") from None
            if abs(d["elevation"]) > MAX_COORD:
                raise ImportFailed(f"{where}: the elevation is over 10 km. Are the units mm?")
        out.append(d)
    return out


def _check_storeys(scene: dict, storeys: list[dict], warnings: list[str]) -> None:
    """Storeys without elements of their own are left out (with a warning); no storey may be over MAX_ELEMENTS."""
    counts: dict[str, int] = {s["id"]: 0 for s in storeys}
    for e in scene["elements"]:
        counts[e["storey"]] += 1
    empty = [s for s in storeys if not counts[s["id"]]]
    if empty:
        names = ", ".join(f"{s['id']} ({s['name']})" for s in empty[:8]) + (" and more" if len(empty) > 8 else "")
        warnings.append(f"{len(empty)} storey(s) have no elements of their own and are left out: {names}.")
        scene["storeys"] = [s for s in storeys if counts[s["id"]]]
    for s in scene["storeys"]:
        if counts[s["id"]] > MAX_ELEMENTS:
            raise ImportFailed(f"Storey {s['id']} ({s['name']}) has {counts[s['id']]} elements; Luna takes up to "
                               f"{MAX_ELEMENTS} per storey. Split it by zone.")


def _storey_slice(scene: dict, storey: dict) -> dict:
    """The storey's own elements in its void: what scene_from_dict must accept for the building to be valid."""
    return {"id": f"{scene['id']}-{storey['id']}", "title": scene["title"], "void": storey["void"],
            "default_clearance_mm": scene.get("default_clearance_mm", 25),
            "clearance_rules": scene.get("clearance_rules") or {},
            "clash_settings": scene.get("clash_settings") or {},
            "elements": [e for e in scene["elements"] if e["storey"] == storey["id"]]}


def _clean_clash_settings(raw) -> dict | None:
    """{"ignore_system_pairs": ["structure|structure"], "ignore_connections": bool}; anything else is dropped."""
    if not isinstance(raw, dict):
        return None
    pairs = set()
    for p in raw.get("ignore_system_pairs") or []:
        if isinstance(p, str) and p.count("|") == 1:
            a, b = (x.strip().lower() for x in p.split("|"))
            if a in SYSTEMS and b in SYSTEMS:
                pairs.add("|".join(sorted((a, b))))
    return {"ignore_system_pairs": sorted(pairs), "ignore_connections": bool(raw.get("ignore_connections", False))}


CONTEXT_KINDS = {"wall", "slab", "roof", "window", "door", "curtain_wall", "stair", "railing", "ceiling",
                 "service", "structure"}  # the last two: elements of other storeys, drawn around a storey's scene
MAX_CONTEXT = 8000


def _clean_context(items, warnings: list[str], storey_ids: set[str] | frozenset[str] = frozenset()) -> list[dict]:
    """Walls, slabs, windows... around the model, for the 3D view only. Bad items are dropped, not fatal.

    Optional keys kept when valid: storey (one of storey_ids) and, on "service" and "structure" items,
    system, element_kind and axis."""
    if not isinstance(items, list):
        return []
    out, dropped = [], 0
    for c in items:
        try:
            lo = [int(round(float(v))) for v in c["box"]["min"]]
            hi = [int(round(float(v))) for v in c["box"]["max"]]
            if len(lo) != 3 or len(hi) != 3 or any(abs(v) > MAX_COORD for v in lo + hi) or any(h < l for l, h in zip(lo, hi)):
                raise ValueError
            kind = c.get("kind") if c.get("kind") in CONTEXT_KINDS else "wall"
            item = {"kind": kind, "name": clean_text(c.get("name", ""), MAX_NAME), "box": {"min": lo, "max": hi}}
            if kind in ("service", "structure"):
                if c.get("system") in SYSTEMS:
                    item["system"] = c["system"]
                if c.get("element_kind") in KINDS:
                    item["element_kind"] = c["element_kind"]
                if c.get("axis") in AXES:
                    item["axis"] = c["axis"]
            storey = c.get("storey")
            if storey is not None and clean_text(storey, 20) in storey_ids:
                item["storey"] = clean_text(storey, 20)
            out.append(item)
        except (KeyError, TypeError, ValueError, AttributeError):
            dropped += 1
    if dropped:
        warnings.append(f"{dropped} building context item(s) had no usable box and are not drawn.")
    if len(out) > MAX_CONTEXT:
        warnings.append(f"The building has {len(out)} walls, slabs and openings; the 3D view draws the first {MAX_CONTEXT}.")
        out = out[:MAX_CONTEXT]
    return out


def import_file(filename: str, data: bytes) -> Imported:
    """Dispatch on the file extension. Raises ImportFailed with a message for the user."""
    source = source_of(filename)
    if len(data) > MAX_BYTES[source]:
        raise ImportFailed(f"The file is {len(data) / 1e6:.1f} MB; .{source} files can be up to {MAX_BYTES[source] // 1_000_000} MB.")
    if source == "csv":
        from .table import parse_csv
        imp = parse_csv(_text(data))
    elif source == "json":
        from .json_scene import parse_json
        imp = parse_json(_text(data))
    elif source == "ifc":
        from .ifc import parse_ifc
        imp = parse_ifc(data, filename)
    else:
        from .pdf import parse_pdf
        imp = parse_pdf(data, filename)
    if not imp.scene.get("title") or imp.scene["title"] == "Uploaded model":
        imp.scene["title"] = clean_text(PurePath(filename).stem.replace("_", " ").replace("-", " "), MAX_NAME) or "Uploaded model"
    return finish(imp.scene, imp.warnings, source)


def _text(data: bytes) -> str:
    for enc in ("utf-8-sig", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ImportFailed("The file is not text. Save it as UTF-8 CSV or JSON.")
