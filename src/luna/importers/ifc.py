"""IFC model to a Luna scene.

Beams, columns, horizontal members, duct and pipe segments and cable trays become axis-aligned boxes in world
coordinates (mm). Fittings, terminals, walls, slabs and everything else are left out and counted in a warning.
"""
from __future__ import annotations

import math
import os
import re
import tempfile
from collections import Counter
from pathlib import PurePath

import numpy as np

from . import MAX_BUILDING_ELEMENTS, MAX_ELEMENTS, STOREY_ID_RE, Imported, ImportFailed, clean_text

MIN_SIZE_MM = 50        # smaller than this in every direction: a stub or a fitting, left out
MIN_THICK_MM = 5        # thinner than this on an axis: padded to this
EARLY_LIMIT = MAX_ELEMENTS * 3 // 2  # refuse before reading geometry when the file is far over the limit
MANY_CLASHES = 200
FAR_MM = 5_000_000      # a model further than 5 km from the origin is moved next to it
JOIN_TOLERANCE_MM = 2
DEFAULT_CLEARANCE_MM = 25
DEFAULT_RULES = {"electrical|hvac": 50, "electrical|plumbing": 100}
KIND_ORDER = ["beam", "column", "duct", "pipe", "gravity_pipe", "sprinkler_main", "tray"]
PREFIX = {"beam": "B", "column": "C", "duct": "D", "pipe": "P", "gravity_pipe": "G", "sprinkler_main": "F", "tray": "T"}
NOUN = {"beam": "beam", "column": "column", "duct": "duct", "pipe": "pipe", "gravity_pipe": "drainage pipe",
        "sprinkler_main": "sprinkler main", "tray": "cable tray"}
PIPE_SERVICE = {"drainage": ("drainage", "gravity_pipe"), "fire": ("fire", "sprinkler_main"),
                "hvac": ("hvac", "pipe"), "plumbing": ("plumbing", "pipe")}
# Words looked for (lower case, letters only) to tell which service a pipe belongs to, checked in this order.
PIPE_WORDS = [
    ("drainage", ("drain", "soil", "waste", "sanitary", "storm", "sewage", "sewer", "rainwater", "gutter")),
    ("fire", ("sprinkler", "fire")),
    ("plumbing", ("domestic", "potable", "coldwater", "watersupply")),
    ("hvac", ("chilled", "heating", "hotwater", "condenser", "hvac", "refrigera")),
]
SEGMENT_WORDS = [  # an IFC2x3 IfcFlowSegment without a type object: guess from its names
    ("pipe", ("pipe",)),
    ("tray", ("tray", "cable", "trunking", "ladder", "busbar", "conduit")),
    ("duct", ("duct", "ventilation", "supplyair", "returnair", "exhaust", "extract", "freshair", "outsideair")),
    ("pipe", ("water", "drain", "sprinkler", "waste", "soil", "heating", "chilled", "gas")),
]
MAX_CONTEXT = 8000
CONTEXT_NOUN = {"wall": "wall", "slab": "slab", "roof": "roof part", "window": "window", "door": "door",
                "curtain_wall": "curtain wall part", "stair": "stair part", "railing": "railing", "ceiling": "ceiling"}
_FITTING_NAME = re.compile(r"\b(elbows?|bends?|tees?|wyes?|unions?|couplings?|reducers?|transitions?)\b", re.IGNORECASE)
_NOT_PHYSICAL = ("IfcFeatureElement", "IfcVirtualElement")  # openings and virtual boundaries are not counted as skipped
_PLACEHOLDERS = {"", "project", "projectname", "projectnumber", "building", "buildingname", "default", "unnamed",
                 "untitled", "none", "notdefined"}


def parse_ifc(data: bytes, filename: str) -> Imported:
    """Read an IFC (STEP) file and return a scene dict with warnings. Raises ImportFailed with a message for the user."""
    f = _open(data)
    warnings: list[str] = []
    schema = str(f.schema)

    # 1. pick the elements Luna checks
    candidates: list[tuple[object, str, str]] = []  # (element, system, kind); kind "member" until we know it is horizontal
    context_els: list[tuple[object, str]] = []  # walls, slabs, windows...: drawn in 3D, never checked for clashes
    skipped: Counter[str] = Counter()
    for el in f.by_type("IfcElement"):
        if any(el.is_a(c) for c in _NOT_PHYSICAL):
            continue
        sk = _classify(el)
        if sk is not None:
            candidates.append((el, *sk))
        elif ck := _context_kind(el):
            context_els.append((el, ck))
        else:
            skipped[el.is_a()] += 1
    if not candidates:
        found = _class_list(skipped + Counter(el.is_a() for el, _ in context_els)) or "no building elements at all"
        raise ImportFailed(f"No beams, columns, ducts, pipes or cable trays found in this IFC file (it has {found}).")
    # a whole building: 2+ storeys hold elements Luna checks. Each storey becomes its own scene (building.split_building).
    container = {el.id(): _storey_entity(el) for el, *_ in candidates + context_els}
    used = {st.id(): st for el, *_ in candidates if (st := container[el.id()]) is not None}
    is_building = len(used) >= 2
    if len(candidates) > (MAX_BUILDING_ELEMENTS * 3 // 2 if is_building else EARLY_LIMIT):
        raise ImportFailed(_too_many(len(candidates), MAX_BUILDING_ELEMENTS if is_building else None))

    # 2. world bounding boxes (mm)
    scale_mm = _unit_scale(f) * 1000.0
    storeys = _storey_table(list(used.values()), scale_mm) if is_building else []
    boxes = _shape_boxes(f, [c[0] for c in candidates] + [c[0] for c in context_els])
    context = _context(context_els, boxes, scale_mm)
    approximated, unreadable = [], []
    for el, _, _ in candidates:
        if el.id() in boxes:
            continue
        box = _fallback_box(el, scale_mm)
        if box is None:
            unreadable.append(_name(el))
        else:
            boxes[el.id()] = box
            approximated.append(_name(el))
    if approximated:
        warnings.append(f"The exact shape of {_n(len(approximated), 'element')} could not be read, so the box comes from "
                        f"its placement and nominal size: {_some(approximated)}.")
    if unreadable:
        warnings.append(f"Left out {_n(len(unreadable), 'element')} whose shape could not be read: {_some(unreadable)}.")

    # 3. elements as boxes, with the small-stuff rules
    items: list[dict] = []
    tiny = padded = 0
    for el, system, kind in candidates:
        if el.id() not in boxes:
            continue
        lo, hi = boxes[el.id()]
        size = [hi[i] - lo[i] for i in range(3)]
        if kind == "member":
            if max(size[0], size[1]) < 2 * size[2]:  # vertical or steep: a post or a brace, not a beam
                skipped[el.is_a()] += 1
                continue
            kind = "beam"
        if all(s < MIN_SIZE_MM for s in size):
            tiny += 1
            continue
        lo, hi = [round(v) for v in lo], [round(v) for v in hi]
        if any(hi[i] - lo[i] < MIN_THICK_MM for i in range(3)):
            padded += 1
            for i in range(3):
                if hi[i] - lo[i] < MIN_THICK_MM:
                    lo[i] -= (MIN_THICK_MM - (hi[i] - lo[i])) // 2
                    hi[i] = lo[i] + MIN_THICK_MM
        items.append({"el": el, "system": system, "kind": kind, "lo": lo, "hi": hi, "axis": _axis(kind, lo, hi),
                      "storey": _code_of(storeys, container[el.id()]) if is_building else None})
    if not items:
        raise ImportFailed("The beams, columns, ducts, pipes and cable trays in this IFC file have no usable 3D shape.")
    if is_building:
        unplaced = [it for it in items if it["storey"] is None]
        for it in unplaced:
            it["storey"] = _storey_at(storeys, it["lo"][2])
        if unplaced:
            warnings.append(f"{_n(len(unplaced), 'element')} {'is' if len(unplaced) == 1 else 'are'} not on a storey in "
                            f"the IFC file, so Luna put {'it' if len(unplaced) == 1 else 'them'} on the storey at "
                            f"{'its' if len(unplaced) == 1 else 'their'} height: {_some([_name(it['el']) for it in unplaced])}.")
        storeys = [s for s in storeys if any(it["storey"] == s["id"] for it in items)]
        if len(storeys) < 2:  # after leaving out stubs and posts only one storey has elements: an ordinary scene
            is_building, storeys = False, []
            for it in items:
                it["storey"] = None
        for c in context if is_building else ():
            # architecture keeps its storey when that storey has elements, else takes the storey at its height
            c["storey"] = _code_of(storeys, container.get(c["el_id"])) or _storey_at(storeys, c["lo"][2])
    if tiny:
        warnings.append(f"Left out {_n(tiny, 'element')} smaller than {MIN_SIZE_MM} mm in every direction "
                        f"(short stubs and pieces), to keep the clash list readable.")
    if padded:
        warnings.append(f"{_n(padded, 'element')} {'was' if padded == 1 else 'were'} thinner than {MIN_THICK_MM} mm on "
                        f"one side and {'was' if padded == 1 else 'were'} padded to {MIN_THICK_MM} mm.")
    if skipped:
        n = sum(skipped.values())
        warnings.append(f"Left out {_n(n, 'element')} that Luna does not check (fittings, terminals, equipment and "
                        f"the like): {_class_list(skipped)}.")
    if context:
        counts = Counter(c["kind"] for c in context)
        shown = ", ".join(f"{n:,} {CONTEXT_NOUN[k]}{'' if n == 1 else 's'}" for k, n in counts.most_common())
        warnings.append(f"Kept {shown} as building context in the 3D view (not checked for clashes).")
    if len(context) > MAX_CONTEXT:
        warnings.append(f"The building has {len(context):,} context parts; the 3D view shows the {MAX_CONTEXT:,} largest.")
        context = sorted(context, key=_volume, reverse=True)[:MAX_CONTEXT]
    before = len(items)
    items, runs = _join_runs(items)
    if runs:
        warnings.append(f"Joined {before - len(items) + runs:,} straight segments that continue each other end to end "
                        f"(same size, same line) into {_n(runs, 'run')}.")
    if len(items) > (MAX_BUILDING_ELEMENTS if is_building else MAX_ELEMENTS):
        raise ImportFailed(_too_many(len(items), MAX_BUILDING_ELEMENTS if is_building else None))
    shift = _recentre(items, context)
    if shift:
        moved = " and ".join(f"{axis} {v / 1000:+,.0f} m" for axis, v in zip("xy", shift) if v)
        warnings.append(f"The model sits far from the origin (site coordinates), so Luna moved it by {moved} "
                        f"to bring it next to the origin. Heights are unchanged.")

    # 4. scene
    elements = _elements(items)
    scene: dict = {"id": "UPLOAD", "title": _title(f, filename), "description": "",
                   "default_clearance_mm": DEFAULT_CLEARANCE_MM, "clearance_rules": dict(DEFAULT_RULES),
                   "elements": elements,
                   "context": [{"kind": c["kind"], "name": c["name"], "box": {"min": c["lo"], "max": c["hi"]},
                                **({"storey": c["storey"]} if c.get("storey") else {})}
                               for c in context]}
    if shift:
        scene["origin_shift_mm"] = list(shift)  # lets merge_imports line up models that were moved differently
    if is_building:
        scene["storeys"], void_note = _storey_voids(storeys, elements, context)
    else:
        scene["void"], void_note = _void(elements)
    warnings.insert(0, void_note)
    if not _clearance_from_model(f, scene):
        warnings.append(f"IFC files carry no clearance rules, so Luna uses {DEFAULT_CLEARANCE_MM} mm between services, "
                        f"50 mm between electrical and HVAC and 100 mm between electrical and plumbing.")
    scene["description"] = _description(f, filename, schema, elements, scene.get("storeys"))
    scene["clash_settings"] = dict(CLASH_SETTINGS)
    warnings.append("Beams meeting columns and pipe or duct pieces joined end to end are not counted as clashes.")
    if is_building:
        from .building import split_building

        busy = [(part["storey"], n) for part in split_building(scene) if (n := _clash_count(part["scene"])) > MANY_CLASHES]
        if busy:
            shown = ", ".join(f"{sid} ({n})" for sid, n in busy[:8])
            warnings.append(f"Some storeys give many clashes: {shown}. Many are probably pieces of one run meeting at "
                            f"fittings, or beams meeting columns.")
    else:
        clashes = _clash_count(scene)
        if clashes > MANY_CLASHES:
            warnings.append(f"This model gives {clashes} clashes. Many are probably pieces of one run meeting at fittings, "
                            f"or beams meeting columns. For a shorter list, upload one zone or level at a time.")
    return Imported(scene=scene, warnings=warnings, source="ifc")


def merge_imports(imports: list[Imported], title: str | None = None) -> Imported:
    """One scene from several models of the same building that share coordinates (e.g. structure + MEP exports).

    Elements get fresh short ids (B1.., D1.., ...), clashes between the models are found like any other, and the
    void is chosen again from all elements. Each model's warnings are kept, prefixed with its title.
    """
    if not imports:
        raise ImportFailed("Nothing to merge.")
    if len(imports) == 1:
        return imports[0]
    shifts = [i.scene.get("origin_shift_mm") or [0, 0] for i in imports]
    items: list[dict] = []
    context: list[dict] = []
    order = 0
    for imp, (sx, sy) in zip(imports, shifts):
        for group, out in ((imp.scene["elements"], items), (imp.scene.get("context") or [], context)):
            for e in group:
                order += 1
                lo, hi = list(e["box"]["min"]), list(e["box"]["max"])
                lo[0], hi[0], lo[1], hi[1] = lo[0] - sx, hi[0] - sx, lo[1] - sy, hi[1] - sy  # back to model coordinates
                out.append({"e": e, "order": order, "kind": e["kind"], "name": e.get("name", ""), "lo": lo, "hi": hi})
    if len(context) > MAX_CONTEXT:
        context = sorted(context, key=_volume, reverse=True)[:MAX_CONTEXT]
    if len(items) > MAX_ELEMENTS:
        raise ImportFailed(f"Together these models have {len(items):,} elements; Luna checks up to {MAX_ELEMENTS:,} "
                           f"at a time. Merge one level or zone of each model.")
    warnings: list[str] = []
    shift = _recentre(items, context)
    if shift:
        scene_shift = list(shift)
        moved = " and ".join(f"{axis} {v / 1000:+,.0f} m" for axis, v in zip("xy", shift) if v)
        warnings.append(f"The models sit far from the origin (site coordinates), so Luna moved them by {moved}.")
    else:
        scene_shift = None
    items.sort(key=lambda it: (KIND_ORDER.index(it["kind"]), it["order"]))
    counters: Counter[str] = Counter()
    elements = []
    for it in items:
        counters[it["kind"]] += 1
        e = {k: v for k, v in it["e"].items() if k not in ("cross_section_mm", "fixed_z", "storey")}
        e["name"] = re.sub(r" \([A-Z]+\d+\)$", "", e["name"])  # the old id suffix of a repeated name
        e.update(id=f"{PREFIX[it['kind']]}{counters[it['kind']]}", box={"min": it["lo"], "max": it["hi"]})
        elements.append(e)
    names = Counter(e["name"] for e in elements)
    for e in elements:
        if names[e["name"]] > 1:
            suffix = f" ({e['id']})"
            e["name"] = e["name"][:120 - len(suffix)] + suffix
    rules: dict[str, int] = {}
    for imp in imports:
        for k, v in (imp.scene.get("clearance_rules") or {}).items():
            rules[k] = max(int(v), rules.get(k, 0))
    scene = {"id": "UPLOAD", "title": title or " + ".join(i.scene.get("title", "") for i in imports)[:120],
             "description": " ".join(i.scene.get("description", "") for i in imports),
             "default_clearance_mm": max(int(i.scene.get("default_clearance_mm", DEFAULT_CLEARANCE_MM)) for i in imports),
             "clearance_rules": rules, "elements": elements,
             "context": [{"kind": c["kind"], "name": c["name"], "box": {"min": c["lo"], "max": c["hi"]}} for c in context]}
    if scene_shift:
        scene["origin_shift_mm"] = scene_shift
    scene["void"], void_note = _void(elements)
    warnings.insert(0, void_note.replace("IFC has no ceiling void, so Luna used", "For the merged models Luna used"))
    for imp in imports:
        name = imp.scene.get("title") or "model"
        warnings.extend(f"{name}: {w}" for w in imp.warnings if "ceiling void" not in w and "clashes. Many" not in w)
    scene["clash_settings"] = dict(CLASH_SETTINGS)
    clashes = _clash_count(scene)
    if clashes > MANY_CLASHES:
        warnings.append(f"Together the models give {clashes} clashes. For a shorter list, merge one zone or level at a time.")
    sources = sorted({i.source for i in imports})
    return Imported(scene=scene, warnings=warnings, source=sources[0] if len(sources) == 1 else "+".join(sources))


# ---------------------------------------------------------------- reading the file

def _open(data: bytes):
    head = data[:4096].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"PK\x03\x04"):
        raise ImportFailed("This looks like a zipped IFC (.ifczip). Unzip it and upload the .ifc file inside.")
    if head.startswith(b"<"):
        raise ImportFailed("This looks like IFC-XML. Export the model as an IFC (STEP) file (.ifc) and upload that.")
    if not head.startswith(b"ISO-10303-21"):
        raise ImportFailed("Not an IFC file: an .ifc file is a text (STEP) file that starts with 'ISO-10303-21'. "
                           "Export IFC2x3, IFC4 or IFC4x3 from your modelling tool.")
    import ifcopenshell

    fd, path = tempfile.mkstemp(suffix=".ifc")
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        try:
            f = ifcopenshell.open(path)
        except Exception as ex:  # ifcopenshell raises several types for broken files
            raise ImportFailed(f"Not an IFC file Luna can read (the file looks damaged: {clean_text(ex, 200)}).") from None
    finally:
        os.unlink(path)
    if not str(getattr(f, "schema", "")).upper().startswith("IFC"):
        raise ImportFailed("Not an IFC file: the STEP file does not use an IFC schema (IFC2x3, IFC4 or IFC4x3).")
    try:
        f.by_type("IfcRoot")
    except Exception:
        raise ImportFailed("Not an IFC file Luna can read: its schema is not supported.") from None
    return f


def _attr(entity, name: str):
    try:
        return getattr(entity, name)
    except AttributeError:
        return None


def _letters(*texts) -> str:
    return re.sub(r"[^a-z]", "", " ".join(str(t) for t in texts if t).lower())


def _name(el) -> str:
    name = clean_text(_attr(el, "Name") or "", 120)
    return name or f"{el.is_a()} {el.GlobalId[:6]}"


def _classify(el) -> tuple[str, str] | None:
    """(system, kind) for the elements Luna checks, else None. IfcMember gets kind "member" (decided by its shape)."""
    if el.is_a("IfcBeam"):
        return "structure", "beam"
    if el.is_a("IfcColumn"):
        return "structure", "column"
    if el.is_a("IfcMember"):
        if _attr(el, "PredefinedType") in ("MULLION", "PLATE") or _in_curtain_wall(el):
            return None
        return "structure", "member"
    if el.is_a("IfcFlowSegment") and _FITTING_NAME.search(str(_attr(el, "Name") or "").split(":")[0]):
        # some exporters write elbows and tees as segments; the family name (before the first ':') gives them away.
        # Only the family: a type name like "Mitered Elbows / Taps" is a routing preference of a straight duct.
        return None
    if el.is_a("IfcDuctSegment"):
        return "hvac", "duct"
    if el.is_a("IfcPipeSegment"):
        return _pipe(el)
    if el.is_a("IfcCableCarrierSegment") or el.is_a("IfcCableSegment"):
        return "electrical", "tray"
    if el.is_a("IfcFlowSegment"):  # IFC2x3 services: the type object (or failing that the names) says what it is
        kind = _segment_kind(el)
        if kind == "duct":
            return "hvac", "duct"
        if kind == "tray":
            return "electrical", "tray"
        if kind == "pipe":
            return _pipe(el)
    return None


def _in_curtain_wall(el) -> bool:
    for rel in _attr(el, "Decomposes") or ():
        if rel.is_a("IfcRelAggregates") and rel.RelatingObject.is_a("IfcCurtainWall"):
            return True
    return False


def _element_type(el):
    import ifcopenshell.util.element

    try:
        return ifcopenshell.util.element.get_type(el)
    except Exception:
        return None


def _systems(el) -> list:
    return [rel.RelatingGroup for rel in _attr(el, "HasAssignments") or ()
            if rel.is_a("IfcRelAssignsToGroup") and rel.RelatingGroup.is_a("IfcSystem")]


def _system_text(group) -> str:
    predefined = _attr(group, "PredefinedType")
    if predefined in ("USERDEFINED", "NOTDEFINED"):
        predefined = None
    return _letters(_attr(group, "Name"), _attr(group, "LongName"), _attr(group, "ObjectType"),
                    _attr(group, "Description"), predefined)


def _segment_kind(el) -> str | None:
    t = _element_type(el)
    if t is not None:
        if t.is_a("IfcDuctSegmentType"):
            return "duct"
        if t.is_a("IfcPipeSegmentType"):
            return "pipe"
        if t.is_a("IfcCableCarrierSegmentType") or t.is_a("IfcCableSegmentType"):
            return "tray"
    text = _letters(_attr(el, "Name"), _attr(el, "ObjectType"), _attr(el, "Description"),
                    _attr(t, "Name") if t is not None else None, *(_system_text(s) for s in _systems(el)))
    for kind, words in SEGMENT_WORDS:
        if any(w in text for w in words):
            return kind
    return None


def _pipe_service(text: str) -> str | None:
    for service, words in PIPE_WORDS:
        if any(w in text for w in words):
            return service
    return None


def _pipe(el) -> tuple[str, str]:
    """Which service a pipe belongs to: its systems first, then 'system' properties, then its type, then its name."""
    def sources():
        for s in _systems(el):
            yield _system_text(s)
        yield _system_properties(el)
        t = _element_type(el)
        predefined = _attr(el, "PredefinedType")
        yield _letters(_attr(t, "Name") if t is not None else None, _attr(t, "PredefinedType") if t is not None else None,
                       _attr(el, "ObjectType"), predefined if predefined not in ("USERDEFINED", "NOTDEFINED") else None,
                       _attr(el, "Description"))
        yield _letters(_attr(el, "Name"))

    for text in sources():
        service = _pipe_service(text)
        if service:
            return PIPE_SERVICE[service]
    return PIPE_SERVICE["plumbing"]


def _system_properties(el) -> str:
    """Text of properties named like 'System Name' or 'System Classification' (how many tools export pipe systems)."""
    import ifcopenshell.util.element

    try:
        psets = ifcopenshell.util.element.get_psets(el)
    except Exception:
        return ""
    return _letters(*(v for props in psets.values() for k, v in props.items()
                      if "system" in k.lower() and isinstance(v, str)))


def _unit_scale(f) -> float:
    """File length unit in metres."""
    import ifcopenshell.util.unit

    try:
        return float(ifcopenshell.util.unit.calculate_unit_scale(f))
    except Exception:
        return 1.0


# ---------------------------------------------------------------- geometry

def _shape_boxes(f, elements: list) -> dict[int, tuple[list[float], list[float]]]:
    """World bounding boxes in mm from the triangulated shapes (the geometry kernel always works in metres)."""
    import ifcopenshell.geom

    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    for name, value in (("disable-opening-subtractions", True), ("no-normals", True), ("weld-vertices", False)):
        try:  # speed-ups only; a box does not change without them
            settings.set(name, value)
        except Exception:
            pass
    out: dict[int, tuple[list[float], list[float]]] = {}
    try:
        it = ifcopenshell.geom.iterator(settings, f, max(1, os.cpu_count() or 1), include=elements)
        if not it.initialize():
            return out
        while True:
            shape = it.get()
            v = np.frombuffer(shape.geometry.verts_buffer, dtype=np.float64).reshape(-1, 3)
            if len(v):
                out[shape.id] = ((v.min(axis=0) * 1000.0).tolist(), (v.max(axis=0) * 1000.0).tolist())
            if not it.next():
                break
    except Exception:  # a kernel failure leaves the rest to the fallback
        pass
    return out


def _fallback_box(el, scale_mm: float) -> tuple[list[float], list[float]] | None:
    """World box from the object placement and the representation items' own extents (file units -> mm)."""
    import ifcopenshell.util.placement

    rep = _attr(el, "Representation")
    if not rep or not _attr(el, "ObjectPlacement"):
        return None
    try:
        m = ifcopenshell.util.placement.get_local_placement(el.ObjectPlacement)
        reps = sorted(rep.Representations, key=lambda r: {"Body": 0, "Box": 1}.get(r.RepresentationIdentifier, 2))
        for r in reps:
            pts = [p for item in r.Items for p in _item_points(item)]
            if pts:
                world = (np.c_[np.asarray(pts, dtype=float), np.ones(len(pts))] @ m.T)[:, :3] * scale_mm
                return world.min(axis=0).tolist(), world.max(axis=0).tolist()
    except Exception:
        return None
    return None


def _item_points(item) -> list[list[float]]:
    """Points bounding one representation item, in the coordinates of the representation."""
    import ifcopenshell.util.placement

    if item.is_a("IfcBoundingBox"):
        c, d = list(item.Corner.Coordinates) + [0.0] * (3 - len(item.Corner.Coordinates)), (item.XDim, item.YDim, item.ZDim)
        return [[c[0] + i * d[0], c[1] + j * d[1], c[2] + k * d[2]] for i in (0, 1) for j in (0, 1) for k in (0, 1)]
    if item.is_a("IfcExtrudedAreaSolid"):
        corners = _profile_corners(item.SweptArea)
        if not corners:
            return []
        dr = list(item.ExtrudedDirection.DirectionRatios) + [0.0] * (3 - len(item.ExtrudedDirection.DirectionRatios))
        length = math.sqrt(sum(v * v for v in dr)) or 1.0
        step = [v / length * item.Depth for v in dr]
        local = [[x, y, 0.0] for x, y in corners] + [[x + step[0], y + step[1], step[2]] for x, y in corners]
        return _transform(local, ifcopenshell.util.placement.get_axis2placement(item.Position) if item.Position else None)
    if item.is_a("IfcMappedItem"):
        pts = [p for sub in item.MappingSource.MappedRepresentation.Items for p in _item_points(sub)]
        return _transform(pts, ifcopenshell.util.placement.get_mappeditem_transformation(item)) if pts else []
    if item.is_a("IfcBooleanResult"):
        return _item_points(item.FirstOperand)
    pts = []  # breps, face sets, sweeps along a polyline: every point they use
    for e in item.file.traverse(item):
        if e.is_a("IfcCartesianPoint") and len(e.Coordinates) == 3:
            pts.append(list(e.Coordinates))
        elif e.is_a("IfcCartesianPointList3D"):
            pts.extend(list(p) for p in e.CoordList)
    radius = _attr(item, "Radius") if item.is_a("IfcSweptDiskSolid") else None
    if radius and pts:
        pts = [[p[0] + dx, p[1] + dy, p[2] + dz] for p in pts for dx in (-radius, radius)
               for dy in (-radius, radius) for dz in (-radius, radius)]
    return pts


def _profile_corners(profile) -> list[tuple[float, float]]:
    """Corners of a 2D profile's bounding rectangle, in the profile's placement."""
    half = None
    for wa, da in (("XDim", "YDim"), ("OverallWidth", "OverallDepth"), ("FlangeWidth", "Depth"), ("Width", "Depth")):
        w, d = _attr(profile, wa), _attr(profile, da)
        if w and d:
            half = (w / 2, d / 2)
            break
    if half is None and _attr(profile, "Radius"):
        half = (profile.Radius, profile.Radius)
    if half is None and _attr(profile, "SemiAxis1"):
        half = (profile.SemiAxis1, profile.SemiAxis2)
    if half is None and _attr(profile, "Depth") and profile.is_a("IfcLShapeProfileDef"):
        half = (profile.Depth / 2, profile.Depth / 2)
    if half is not None:
        corners = [(-half[0], -half[1]), (half[0], -half[1]), (half[0], half[1]), (-half[0], half[1])]
        pos = _attr(profile, "Position")
        if pos is None:
            return corners
        o = pos.Location.Coordinates
        r = pos.RefDirection.DirectionRatios if pos.RefDirection else (1.0, 0.0)
        n = math.hypot(r[0], r[1]) or 1.0
        c, s = r[0] / n, r[1] / n
        return [(o[0] + x * c - y * s, o[1] + x * s + y * c) for x, y in corners]
    if profile.is_a("IfcDerivedProfileDef"):
        return _profile_corners(profile.ParentProfile)
    curve = _attr(profile, "OuterCurve")
    if curve is None:
        return []
    pts = []
    for e in profile.file.traverse(curve):
        if e.is_a("IfcCartesianPoint") and len(e.Coordinates) == 2:
            pts.append(tuple(e.Coordinates))
        elif e.is_a("IfcCartesianPointList2D"):
            pts.extend(tuple(p) for p in e.CoordList)
    return pts


def _transform(points: list[list[float]], m) -> list[list[float]]:
    if m is None or not points:
        return points
    p = np.c_[np.asarray(points, dtype=float), np.ones(len(points))] @ np.asarray(m, dtype=float).T
    return p[:, :3].tolist()


# ---------------------------------------------------------------- building context (3D view only)

def _context_kind(el) -> str | None:
    """Architectural parts drawn around the services so the model reads as a building."""
    predefined = _attr(el, "PredefinedType")
    if el.is_a("IfcWall"):
        return "wall"
    if el.is_a("IfcSlab"):
        return "roof" if predefined == "ROOF" else "slab"
    if el.is_a("IfcRoof"):
        return "roof"
    if el.is_a("IfcWindow"):
        return "window"
    if el.is_a("IfcDoor"):
        return "door"
    if el.is_a("IfcCurtainWall") or el.is_a("IfcPlate") or (el.is_a("IfcMember") and (
            predefined == "MULLION" or _in_curtain_wall(el))):
        return "curtain_wall"
    if el.is_a("IfcStair") or el.is_a("IfcStairFlight"):
        return "stair"
    if el.is_a("IfcRailing"):
        return "railing"
    if el.is_a("IfcCovering") and predefined == "CEILING":
        return "ceiling"
    return None


def _context(context_els: list, boxes: dict, scale_mm: float) -> list[dict]:
    out = []
    for el, kind in context_els:
        box = boxes.get(el.id()) or _fallback_box(el, scale_mm)
        if box is None:
            continue  # aggregates (a roof made of slabs, a stair of flights) often have no shape of their own
        lo, hi = [round(v) for v in box[0]], [round(v) for v in box[1]]
        hi = [max(hi[i], lo[i] + 1) for i in range(3)]
        out.append({"kind": kind, "name": _name(el), "lo": lo, "hi": hi, "el_id": el.id()})
    return out


def _volume(c: dict) -> int:
    return math.prod(c["hi"][i] - c["lo"][i] for i in range(3))


# ---------------------------------------------------------------- storeys (a whole building in one file)

def _storey_entity(el):
    """The IfcBuildingStorey an element is on: its spatial container (IfcRelContainedInSpatialStructure), walking up
    through aggregates and nests (a flight in a stair, a space in a storey). None when it is not on a storey."""
    node = el
    for _ in range(25):  # bounded: a broken file may have a cycle
        if node is None:
            return None
        if node.is_a("IfcBuildingStorey"):
            return node
        parent = None
        for rel in _attr(node, "ContainedInStructure") or ():
            parent = rel.RelatingStructure
            break
        if parent is None:
            for rel in tuple(_attr(node, "Decomposes") or ()) + tuple(_attr(node, "Nests") or ()):
                parent = _attr(rel, "RelatingObject")
                if parent is not None:
                    break
        node = parent
    return None


def _storey_code(name: str, taken: set[str], n: int) -> str:
    """A short storey id (1-6 letters or digits) from its name: 'Level 1' -> L1, 'Basement 2' -> B2, 'Roof' -> Roof."""
    tokens = re.findall(r"[A-Za-z]+|\d+", name)
    if len(tokens) >= 2:
        base = "".join(t if t.isdigit() else t[0].upper() for t in tokens)[:6]
    else:
        base = "".join(tokens)[:6]
    if not STOREY_ID_RE.match(base):
        base = f"S{n}"
    code = base
    for letter in "bcdefghijklmnopqrstuvwxyz":
        if code not in taken:
            return code
        code = base[:5] + letter
    k = n
    while code in taken:
        code, k = f"S{k}"[:6], k + 1
    return code


def _storey_table(entities: list, scale_mm: float) -> list[dict]:
    """The storeys holding elements, bottom to top: id, name, elevation (mm, from Elevation) and z (world mm)."""
    import ifcopenshell.util.placement

    rows = []
    for order, st in enumerate(sorted(entities, key=lambda s: s.id())):
        z = None
        try:
            if _attr(st, "ObjectPlacement"):
                z = float(ifcopenshell.util.placement.get_local_placement(st.ObjectPlacement)[2][3]) * scale_mm
        except Exception:
            z = None
        raw = _attr(st, "Elevation")
        elevation = round(float(raw) * scale_mm) if raw is not None else (round(z) if z is not None else None)
        rows.append({"entity_id": st.id(), "name": clean_text(_attr(st, "Name") or _attr(st, "LongName") or "", 120),
                     "elevation": elevation, "z": z if z is not None else elevation, "order": order,
                     "given_void": _given_void(st)})
    rows.sort(key=lambda r: (r["z"] is None, r["z"] or 0, r["order"]))
    taken: set[str] = set()
    for n, r in enumerate(rows, start=1):
        r["id"] = _storey_code(r["name"], taken, n)
        taken.add(r["id"])
        r["name"] = r["name"] or f"Storey {r['id']}"
    return rows


def _given_void(storey) -> dict | None:
    """A ceiling void stated in the file: a 'Luna_Storey' property set with VoidBottomMm and VoidTopMm (mm, z up)."""
    import ifcopenshell.util.element

    try:
        props = ifcopenshell.util.element.get_psets(storey).get("Luna_Storey") or {}
        bottom, top = props.get("VoidBottomMm"), props.get("VoidTopMm")
        if isinstance(bottom, bool) or isinstance(top, bool):
            return None
        bottom, top = round(float(bottom)), round(float(top))
    except (TypeError, ValueError, AttributeError):
        return None
    if abs(bottom) > 10_000_000 or abs(top) > 10_000_000 or top - bottom < MIN_SIZE_MM:
        return None
    return {"bottom": bottom, "top": top}


def _given_openings(beam, shift: float = 0) -> dict | None:
    """Web openings the engineer allows in a beam, from a 'Luna_Element' property set: OpeningMaxMm and the zone
    along the beam, OpeningZoneStartMm..OpeningZoneEndMm (world mm along its axis)."""
    import ifcopenshell.util.element

    try:
        props = ifcopenshell.util.element.get_psets(beam).get("Luna_Element") or {}
        size, start, end = (props.get(k) for k in ("OpeningMaxMm", "OpeningZoneStartMm", "OpeningZoneEndMm"))
        if any(isinstance(v, bool) for v in (size, start, end)):
            return None
        size, start, end = round(float(size)), round(float(start) + shift), round(float(end) + shift)
    except (TypeError, ValueError, AttributeError):
        return None
    if not 0 < size <= 5000 or end <= start or max(abs(start), abs(end)) > 10_000_000:
        return None
    return {"max_size_mm": size, "zone": [start, end]}


def _code_of(storeys: list[dict], entity) -> str | None:
    if entity is None:
        return None
    return next((s["id"] for s in storeys if s["entity_id"] == entity.id()), None)


def _storey_at(storeys: list[dict], z: float) -> str:
    """The storey at a height: the highest one whose level is at or below z (100 mm tolerance), else the lowest."""
    at = [s for s in storeys if s["z"] is not None and s["z"] <= z + 100]
    return (at[-1] if at else storeys[0])["id"]


def _storey_voids(storeys: list[dict], elements: list[dict], context: list[dict]) -> tuple[list[dict], str]:
    """Each storey's ceiling void: from 50 mm under its lowest horizontal service (rounded down to 50 mm) up to the
    underside of the next slab above it (one over its elements in plan, below the next storey's level), or failing
    that the top of its highest beam, or of its highest element."""
    slabs = [c for c in context if c["kind"] in ("slab", "roof")]
    out, shown = [], []
    given = 0
    for i, st in enumerate(storeys):
        if st.get("given_void"):
            given += 1
            storey = {"id": st["id"], "name": st["name"], "void": dict(st["given_void"])}
            if st["elevation"] is not None:
                storey["elevation"] = int(st["elevation"])
            out.append(storey)
            continue
        own = [e for e in elements if e.get("storey") == st["id"]]
        flat = [e for e in own if e["axis"] != "z"] or own
        services = [e for e in own if e["system"] != "structure"]
        services = [e for e in services if e["axis"] != "z"] or services
        if services:
            bottom = (min(e["box"]["min"][2] for e in services) - 50) // 50 * 50
        else:
            bottom = min(e["box"]["min"][2] for e in own)
        x0, y0 = min(e["box"]["min"][0] for e in own), min(e["box"]["min"][1] for e in own)
        x1, y1 = max(e["box"]["max"][0] for e in own), max(e["box"]["max"][1] for e in own)
        next_z = next((s["z"] for s in storeys[i + 1:] if s["z"] is not None), None)
        undersides = [c["lo"][2] for c in slabs
                      if c["lo"][2] > bottom + MIN_SIZE_MM and (next_z is None or c["lo"][2] <= next_z + 50)
                      and c["lo"][0] < x1 and c["hi"][0] > x0 and c["lo"][1] < y1 and c["hi"][1] > y0]
        beams = [e["box"]["max"][2] for e in own if e["kind"] == "beam" and e["box"]["max"][2] > bottom]
        if undersides:
            top = min(undersides)
        elif beams:
            top = max(beams)
        else:
            top = max(e["box"]["max"][2] for e in flat)
        top = max(round(top), bottom + MIN_SIZE_MM)
        storey = {"id": st["id"], "name": st["name"], "void": {"bottom": int(bottom), "top": int(top)}}
        if st["elevation"] is not None:
            storey["elevation"] = int(st["elevation"])
        out.append(storey)
        shown.append(f"{st['id']} {bottom} to {top} mm")
    note = f"This IFC file holds {len(storeys)} storeys, each checked as its own scene."
    if given:
        note += f" {given} storey(s) state their ceiling void in the file."
    if shown:
        listed = "; ".join(shown[:12]) + ("; ..." if len(shown) > 12 else "")
        note += (f" For the others Luna chose one, from 50 mm below the lowest service up to the slab above "
                 f"(or the highest beam): {listed}.")
    return out, note


# ---------------------------------------------------------------- scene building

def _axis(kind: str, lo: list[int], hi: list[int]) -> str:
    sx, sy, sz = (hi[i] - lo[i] for i in range(3))
    if kind == "column" or (kind != "beam" and sz > max(sx, sy)):  # columns, and services that rise (risers)
        return "z"
    return "x" if sx >= sy else "y"


def _join_runs(items: list[dict]) -> tuple[list[dict], int]:
    """Join horizontal segments of one kind that continue each other end to end with the same cross-section.

    Models split straight runs into many touching segments; as separate boxes every joint would be a clash.
    Returns the remaining items and how many joined runs were made.
    """
    groups: dict[tuple, list[dict]] = {}
    for it in items:
        if it["axis"] == "z":
            continue
        a = 0 if it["axis"] == "x" else 1
        o = 1 - a
        key = (it["kind"], it["system"], it["axis"], it["lo"][o], it["hi"][o], it["lo"][2], it["hi"][2], it.get("storey"))
        groups.setdefault(key, []).append(it)
    dropped: set[int] = set()
    runs = 0
    for key, group in groups.items():
        if len(group) < 2:
            continue
        a = 0 if key[2] == "x" else 1
        group.sort(key=lambda it: it["lo"][a])
        run = group[0]
        for it in group[1:]:
            if abs(it["lo"][a] - run["hi"][a]) <= JOIN_TOLERANCE_MM:  # touching, not overlapping (a duplicate stays)
                run["hi"][a] = max(run["hi"][a], it["hi"][a])
                dropped.add(id(it))
                runs += 0 if run.get("joined") else 1
                run["joined"] = True
            else:
                run = it
    return [it for it in items if id(it) not in dropped], runs


def _recentre(items: list[dict], context: list[dict] | None = None) -> tuple[int, int] | None:
    """Move a far-away (georeferenced) model next to the origin in plan. Returns the shift applied, or None.

    The shift is chosen from the checked elements; the context boxes move with them."""
    far = max(max(abs(it["lo"][i]), abs(it["hi"][i])) for it in items for i in (0, 1))
    if far <= FAR_MM:
        return None
    dx = -(min(it["lo"][0] for it in items) // 1000) * 1000
    dy = -(min(it["lo"][1] for it in items) // 1000) * 1000
    for it in items + (context or []):
        for v in (it["lo"], it["hi"]):
            v[0] += dx
            v[1] += dy
    for it in items:  # positions stated along a beam (its opening zone) move with it
        it["shift_along"] = {"x": dx, "y": dy}.get(it.get("axis"), 0)
    return dx, dy


def _elements(items: list[dict]) -> list[dict]:
    items = sorted(items, key=lambda it: (KIND_ORDER.index(it["kind"]), it["el"].id()))
    counters: Counter[str] = Counter()
    out = []
    for it in items:
        counters[it["kind"]] += 1
        e = {"id": f"{PREFIX[it['kind']]}{counters[it['kind']]}", "name": _name(it["el"]), "system": it["system"],
             "kind": it["kind"], "axis": it["axis"], "box": {"min": it["lo"], "max": it["hi"]}}
        if it["kind"] in ("duct", "tray"):
            e["can_resize"] = it["axis"] != "z"  # resizing keeps the bottom and changes the height: not for risers
        if it["kind"] == "beam" and (op := _given_openings(it["el"], it.get("shift_along", 0))):
            e["openings"] = op
        if it.get("storey"):
            e["storey"] = it["storey"]
        out.append(e)
    names = Counter(e["name"] for e in out)
    for e in out:
        if names[e["name"]] > 1:  # the same name on many elements: add the id so the clash list can tell them apart
            suffix = f" ({e['id']})"
            e["name"] = e["name"][:120 - len(suffix)] + suffix
    return out


def _void(elements: list[dict]) -> tuple[dict, str]:
    services = [e for e in elements if e["system"] != "structure"]
    # risers pass through the void from below, so the lowest horizontal service sets the bottom
    services = [e for e in services if e["axis"] != "z"] or services
    beams = [e for e in elements if e["kind"] == "beam"]
    top_all = max(e["box"]["max"][2] for e in elements)
    if services:
        low = min(e["box"]["min"][2] for e in services)
        bottom = (low - 50) // 50 * 50
        why_bottom = f"50 mm below the lowest service ({low} mm), rounded down to 50 mm"
    else:
        bottom = min(e["box"]["min"][2] for e in elements)
        why_bottom = f"the lowest element ({bottom} mm), as there are no services"
    if beams and max(e["box"]["max"][2] for e in beams) > bottom:
        top = max(e["box"]["max"][2] for e in beams)
        why_top = "the top of the highest beam"
    else:
        top = max(top_all, bottom + MIN_SIZE_MM)
        why_top = "the top of the highest element"
    return {"bottom": bottom, "top": top}, f"IFC has no ceiling void, so Luna used {bottom}-{top} mm: from {why_bottom}, up to {why_top}."


def _clearance_from_model(f, scene: dict) -> bool:
    """Clearances stored in a 'Luna_ClashSettings' property set on the project (Luna's sample files have one)."""
    import ifcopenshell.util.element

    from .table import apply_meta

    for project in f.by_type("IfcProject"):
        try:
            props = ifcopenshell.util.element.get_psets(project).get("Luna_ClashSettings")
        except Exception:
            props = None
        if not props:
            continue
        meta = {}
        if props.get("DefaultClearanceMm") is not None:
            meta["clearance"] = str(props["DefaultClearanceMm"])
        if props.get("ClearanceRules"):
            meta["clearance_rule"] = str(props["ClearanceRules"])
        scene["clearance_rules"] = {}
        apply_meta(scene, meta)
        return True
    return False


def _title(f, filename: str) -> str:
    base = PurePath(filename or "model.ifc").name
    for cls in ("IfcProject", "IfcBuilding"):
        for entity in f.by_type(cls):
            for attr in ("Name", "LongName"):
                text = clean_text(_attr(entity, attr) or "", 120)
                if text and _letters(text) not in _PLACEHOLDERS:
                    return f"{text} · {base}"
    return base


def _description(f, filename: str, schema: str, elements: list[dict], storeys: list[dict] | None = None) -> str:
    counts = Counter(e["kind"] for e in elements)
    parts = [_n(counts[k], NOUN[k]) for k in KIND_ORDER if counts[k]]
    summary = f"Imported from {PurePath(filename or 'model.ifc').name} ({schema}): {', '.join(parts)}."
    if storeys:
        summary += f" {len(storeys)} storeys: {', '.join(s['id'] for s in storeys[:20])}{' ...' if len(storeys) > 20 else ''}."
    projects = f.by_type("IfcProject")
    given = clean_text(_attr(projects[0], "Description") or "", 300) if projects else ""
    return f"{given} {summary}" if given else summary


# Real models: structure never moves, so beam-column joints are not clashes; nor are pieces of one run at a joint.
CLASH_SETTINGS = {"ignore_system_pairs": ["structure|structure"], "ignore_connections": True}


def _clash_count(scene: dict) -> int:
    """Clashes geometry.detect will report for this scene (with its clash settings)."""
    from .. import geometry
    from ..scene import scene_from_dict
    try:
        return len(geometry.detect(scene_from_dict({**scene, "title": scene.get("title") or "model"})))
    except (KeyError, TypeError, ValueError):
        return 0


def count_clashes(elements: list[dict], default_mm: int, rules: dict[str, int]) -> int:
    """Number of clashes geometry.detect would report (hard overlaps and clearance breaches), vectorised."""
    n = len(elements)
    if n < 2:
        return 0
    lo = np.array([e["box"]["min"] for e in elements], dtype=float)
    hi = np.array([e["box"]["max"] for e in elements], dtype=float)
    names = sorted({e["system"] for e in elements})
    idx = np.array([names.index(e["system"]) for e in elements])
    need = np.array([[max(default_mm, int(rules.get("|".join(sorted((a, b))), 0))) for b in names] for a in names])
    total = 0
    for i in range(n - 1):
        jl, jh = lo[i + 1:], hi[i + 1:]
        ext = np.minimum(jh, hi[i]) - np.maximum(jl, lo[i])
        hard = (ext > 0).all(axis=1)
        d = np.maximum(0, np.maximum(jl - hi[i], lo[i] - jh))
        gap = np.floor(np.sqrt((d * d).sum(axis=1)))
        total += int((hard | (gap < need[idx[i], idx[i + 1:]])).sum())
    return total


# ---------------------------------------------------------------- wording

def _n(count: int, noun: str) -> str:
    return f"{count:,} {noun}{'' if count == 1 else 's'}"


def _some(names: list[str], limit: int = 5) -> str:
    shown = ", ".join(names[:limit])
    return shown + (f" and {len(names) - limit} more" if len(names) > limit else "")


def _class_list(counts: Counter, limit: int = 8) -> str:
    top = counts.most_common()
    text = ", ".join(f"{n:,} {cls}" for cls, n in top[:limit])
    rest = sum(n for _, n in top[limit:])
    return text + (f" and {rest:,} more of {len(top) - limit} other types" if rest else "")


def _too_many(n: int, limit: int | None = None) -> str:
    if limit is not None:  # a whole building
        return (f"This IFC file has {n:,} beams, columns, ducts, pipes and cable trays; Luna checks up to {limit:,} "
                f"in one building ({MAX_ELEMENTS:,} per storey). Export part of the building and upload that.")
    return (f"This IFC file has {n:,} beams, columns, ducts, pipes and cable trays; Luna checks up to {MAX_ELEMENTS:,} "
            f"at a time. Export one level or zone of the model and upload that.")
