"""Build a synthetic IFC file from a Luna scene JSON (for sample uploads and importer tests).

    uv run python scripts/make_sample_ifc.py scenes/S09.json samples/corridor-level3.ifc --title "Corridor level 3 (IFC)"

Every element becomes the matching IFC class with an extruded rectangle body that matches its scene box exactly.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.system
import ifcopenshell.api.type
import ifcopenshell.api.unit

# system -> (IFC system name, IfcDistributionSystemEnum)
PIPE_SYSTEMS = {
    "drainage": ("Drainage", "DRAINAGE"),
    "fire": ("Sprinkler", "FIREPROTECTION"),
    "hvac": ("Chilled water", "CHILLEDWATER"),
    "plumbing": ("Domestic water", "DOMESTICCOLDWATER"),
}
PIPE_KINDS = {"pipe", "gravity_pipe", "sprinkler_main"}
# kind -> (IFC4 class, predefined type)
IFC4_CLASS = {
    "beam": ("IfcBeam", "BEAM"),
    "column": ("IfcColumn", "COLUMN"),
    "duct": ("IfcDuctSegment", "RIGIDSEGMENT"),
    "tray": ("IfcCableCarrierSegment", "CABLETRAYSEGMENT"),
    "pipe": ("IfcPipeSegment", "RIGIDSEGMENT"),
    "gravity_pipe": ("IfcPipeSegment", "RIGIDSEGMENT"),
    "sprinkler_main": ("IfcPipeSegment", "RIGIDSEGMENT"),
}
# kind -> (IFC2X3 type class, predefined type, type name) for IfcFlowSegment services
IFC2X3_TYPE = {
    "duct": ("IfcDuctSegmentType", "RIGIDSEGMENT", "Duct segment type"),
    "tray": ("IfcCableCarrierSegmentType", "CABLETRAYSEGMENT", "Cable tray segment type"),
    "pipe": ("IfcPipeSegmentType", "RIGIDSEGMENT", "Pipe segment type"),
}


def _rules_text(rules: dict) -> str:
    return "; ".join(f"{k}={int(v)}" for k, v in sorted(rules.items()))


def scene_to_ifc(scene: dict, title: str | None = None, units: str = "mm", schema: str = "IFC4",
                 shell: bool = False) -> ifcopenshell.file:
    """shell=True also adds a simple building around the scene (slabs, walls, windows, ceiling, column grid)."""
    if units not in ("mm", "m"):
        raise ValueError("units must be mm or m")
    if schema not in ("IFC4", "IFC2X3"):
        raise ValueError("schema must be IFC4 or IFC2X3")
    k = 1.0 if units == "mm" else 0.001  # scene mm -> file length unit

    f = ifcopenshell.api.project.create_file(version=schema)
    if schema == "IFC2X3":  # IFC2X3 requires an owner history on every rooted entity; the api finds these
        org = f.createIfcOrganization(None, "Luna")
        f.createIfcPersonAndOrganization(f.createIfcPerson(None, "Sample", "Luna"), org)
        f.createIfcApplication(org, "0.1", "Luna sample generator", "luna-sample")
    project = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name=title or scene.get("title") or "Luna sample")
    project.Description = scene.get("description") or None
    length = ifcopenshell.api.unit.add_si_unit(f, unit_type="LENGTHUNIT", prefix="MILLI" if units == "mm" else None)
    ifcopenshell.api.unit.assign_unit(f, units=[length])
    model = ifcopenshell.api.context.add_context(f, context_type="Model")
    body = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                                target_view="MODEL_VIEW", parent=model)

    def point(x: float, y: float, z: float):
        return f.createIfcCartesianPoint((float(x), float(y), float(z)))

    def axis3(location=(0.0, 0.0, 0.0), axis=None, ref=None):
        return f.createIfcAxis2Placement3D(
            point(*location),
            f.createIfcDirection(axis) if axis else None,
            f.createIfcDirection(ref) if ref else None,
        )

    def placement(rel_to=None, location=(0.0, 0.0, 0.0)):
        return f.createIfcLocalPlacement(rel_to, axis3(location))

    site = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Site")
    building = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name="Building")
    storey = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="Level")
    storey.Elevation = 0.0
    site.ObjectPlacement = placement()
    building.ObjectPlacement = placement(site.ObjectPlacement)
    storey.ObjectPlacement = placement(building.ObjectPlacement)
    ifcopenshell.api.aggregate.assign_object(f, products=[site], relating_object=project)
    ifcopenshell.api.aggregate.assign_object(f, products=[building], relating_object=site)
    ifcopenshell.api.aggregate.assign_object(f, products=[storey], relating_object=building)

    pset = ifcopenshell.api.pset.add_pset(f, product=project, name="Luna_ClashSettings")
    ifcopenshell.api.pset.edit_pset(f, pset=pset, properties={
        "DefaultClearanceMm": int(scene.get("default_clearance_mm", 25)),
        "ClearanceRules": _rules_text(scene.get("clearance_rules") or {}),
    })

    systems: dict[str, object] = {}
    types: dict[str, object] = {}

    def system_for(name: str, predefined: str):
        if name not in systems:
            cls = "IfcDistributionSystem" if schema != "IFC2X3" else "IfcSystem"
            s = ifcopenshell.api.system.add_system(f, ifc_class=cls)
            s.Name = name
            if cls == "IfcDistributionSystem":
                s.PredefinedType = predefined
            systems[name] = s
        return systems[name]

    def type_for(kind: str):
        key = "pipe" if kind in PIPE_KINDS else kind
        if key not in types:
            cls, predefined, name = IFC2X3_TYPE[key]
            types[key] = ifcopenshell.api.root.create_entity(f, ifc_class=cls, predefined_type=predefined, name=name)
        return types[key]

    def give_box(el, box_min, box_max, axis: str) -> None:
        """Place el at the box's min corner with an extruded rectangle body along axis that fills the box exactly."""
        lo = [v * k for v in box_min]
        hi = [v * k for v in box_max]
        sx, sy, sz = (hi[i] - lo[i] for i in range(3))
        el.ObjectPlacement = placement(storey.ObjectPlacement, lo)
        if axis == "x":
            pos, xdim, ydim, depth = axis3(axis=(1.0, 0.0, 0.0), ref=(0.0, 1.0, 0.0)), sy, sz, sx
        elif axis == "y":
            pos, xdim, ydim, depth = axis3(axis=(0.0, 1.0, 0.0), ref=(0.0, 0.0, 1.0)), sz, sx, sy
        else:
            pos, xdim, ydim, depth = axis3(), sx, sy, sz
        profile = f.createIfcRectangleProfileDef(
            "AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((xdim / 2, ydim / 2)), None),
            float(xdim), float(ydim))
        solid = f.createIfcExtrudedAreaSolid(profile, pos, f.createIfcDirection((0.0, 0.0, 1.0)), float(depth))
        rep = f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [solid])
        ifcopenshell.api.geometry.assign_representation(f, product=el, representation=rep)

    products = []
    for e in scene["elements"]:
        kind = e["kind"]
        cls, predefined = IFC4_CLASS[kind]
        is_service = kind not in ("beam", "column")
        if schema == "IFC2X3":
            if is_service:
                el = ifcopenshell.api.root.create_entity(f, ifc_class="IfcFlowSegment", name=e.get("name") or e["id"])
                ifcopenshell.api.type.assign_type(f, related_objects=[el], relating_type=type_for(kind))
            else:
                el = ifcopenshell.api.root.create_entity(f, ifc_class=cls, name=e.get("name") or e["id"])
        else:
            el = ifcopenshell.api.root.create_entity(f, ifc_class=cls, predefined_type=predefined,
                                                     name=e.get("name") or e["id"])
        give_box(el, e["box"]["min"], e["box"]["max"], e.get("axis") or ("z" if kind == "column" else "x"))
        if kind in PIPE_KINDS:
            name, sys_type = PIPE_SYSTEMS.get(e["system"], PIPE_SYSTEMS["plumbing"])
            ifcopenshell.api.system.assign_system(f, products=[el], system=system_for(name, sys_type))
        products.append(el)
    if shell and scene["elements"]:
        products += _building_shell(f, scene, give_box)
    if products:
        ifcopenshell.api.spatial.assign_container(f, products=products, relating_structure=storey)
    return f


def _building_shell(f, scene: dict, give_box) -> list:
    """A simple building around the services: floor slab, slab above the void, four walls with windows, a ceiling,
    and a column grid kept 500 mm clear of every scene element (so the scene's clashes stay the same)."""
    els = scene["elements"]
    x0, y0 = min(e["box"]["min"][0] for e in els), min(e["box"]["min"][1] for e in els)
    x1, y1 = max(e["box"]["max"][0] for e in els), max(e["box"]["max"][1] for e in els)
    void = scene.get("void") or {}
    top = int(void.get("top", max(e["box"]["max"][2] for e in els)))
    bottom = int(void.get("bottom", min(e["box"]["min"][2] for e in els)))
    m, t = 1000, 200  # margin from the services to the inside of the walls; wall thickness
    X0, Y0, X1, Y1 = x0 - m, y0 - m, x1 + m, y1 + m
    out = []

    def add(cls, name, lo, hi, axis, predefined=None):
        if f.schema == "IFC2X3" and cls in ("IfcColumn", "IfcWindow"):
            predefined = None  # no PredefinedType on these in IFC2X3
        el = ifcopenshell.api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        give_box(el, lo, hi, axis)
        out.append(el)

    add("IfcSlab", "Floor slab", [X0 - t, Y0 - t, -250], [X1 + t, Y1 + t, 0], "z", "FLOOR")
    add("IfcSlab", "Slab above (next level)", [X0 - t, Y0 - t, top], [X1 + t, Y1 + t, top + 250], "z", "FLOOR")
    add("IfcCovering", "Suspended ceiling", [X0, Y0, bottom - 20], [X1, Y1, bottom], "z", "CEILING")
    add("IfcWall", "External wall south", [X0 - t, Y0 - t, 0], [X1 + t, Y0, top], "x")
    add("IfcWall", "External wall north", [X0 - t, Y1, 0], [X1 + t, Y1 + t, top], "x")
    add("IfcWall", "External wall west", [X0 - t, Y0, 0], [X0, Y1, top], "y")
    add("IfcWall", "External wall east", [X1, Y0, 0], [X1 + t, Y1, top], "y")
    n = 0
    for ya, yb, side in ((Y0 - t, Y0, "south"), (Y1, Y1 + t, "north")):
        x = X0 + 1500
        while x + 1500 <= X1 - 1000:
            n += 1
            add("IfcWindow", f"Window W{n} ({side})", [x, ya, 900], [x + 1500, yb, min(2100, top - 100)], "x")
            x += 4000
    c = 0
    xs = list(range(X0 + 200, X1 - 500, 6000)) + [X1 - 500]
    for ya in (Y0 + 200, Y1 - 500):
        for x in xs:
            c += 1
            add("IfcColumn", f"Column GC-{c} (300x300)", [x, ya, 0], [x + 300, ya + 300, top], "z", "COLUMN")
    return out


# building context kind -> (IFC4 class, predefined type)
CONTEXT_CLASS = {
    "slab": ("IfcSlab", "FLOOR"), "roof": ("IfcSlab", "ROOF"), "wall": ("IfcWall", None),
    "window": ("IfcWindow", "WINDOW"), "door": ("IfcDoor", "DOOR"), "curtain_wall": ("IfcCurtainWall", None),
    "stair": ("IfcStair", None), "railing": ("IfcRailing", None), "ceiling": ("IfcCovering", "CEILING"),
}


def building_to_ifc(building: dict, pipe_systems: dict[str, tuple[str, str]] | None = None) -> ifcopenshell.file:
    """An IFC4 file (mm) for a Luna building file: one IfcBuildingStorey per storey (Name = storey id, LongName = its
    name, Elevation set, pset Luna_Storey with the ceiling void), each element and context item contained in its
    storey with Tag = the element id. pipe_systems maps element id -> (IFC system name, IfcDistributionSystemEnum);
    pipes without an entry get the default system for their Luna system (PIPE_SYSTEMS)."""
    pipe_systems = pipe_systems or {}
    f = ifcopenshell.api.project.create_file(version="IFC4")
    title = building.get("title") or "Luna building"
    project = ifcopenshell.api.root.create_entity(f, ifc_class="IfcProject", name=title)
    project.Description = building.get("description") or None
    length = ifcopenshell.api.unit.add_si_unit(f, unit_type="LENGTHUNIT", prefix="MILLI")
    ifcopenshell.api.unit.assign_unit(f, units=[length])
    model = ifcopenshell.api.context.add_context(f, context_type="Model")
    body = ifcopenshell.api.context.add_context(f, context_type="Model", context_identifier="Body",
                                                target_view="MODEL_VIEW", parent=model)

    def point(x: float, y: float, z: float):
        return f.createIfcCartesianPoint((float(x), float(y), float(z)))

    def axis3(location=(0.0, 0.0, 0.0), axis=None, ref=None):
        return f.createIfcAxis2Placement3D(point(*location), f.createIfcDirection(axis) if axis else None,
                                           f.createIfcDirection(ref) if ref else None)

    def placement(rel_to=None, location=(0.0, 0.0, 0.0)):
        return f.createIfcLocalPlacement(rel_to, axis3(location))

    site = ifcopenshell.api.root.create_entity(f, ifc_class="IfcSite", name="Site")
    bldg = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuilding", name=title)
    site.ObjectPlacement = placement()
    bldg.ObjectPlacement = placement(site.ObjectPlacement)
    ifcopenshell.api.aggregate.assign_object(f, products=[site], relating_object=project)
    ifcopenshell.api.aggregate.assign_object(f, products=[bldg], relating_object=site)
    pset = ifcopenshell.api.pset.add_pset(f, product=project, name="Luna_ClashSettings")
    settings = building.get("clash_settings") or {}
    ifcopenshell.api.pset.edit_pset(f, pset=pset, properties={
        "DefaultClearanceMm": int(building.get("default_clearance_mm", 25)),
        "ClearanceRules": _rules_text(building.get("clearance_rules") or {}),
        "IgnoreSystemPairs": "; ".join(settings.get("ignore_system_pairs") or []),
        "IgnoreConnections": bool(settings.get("ignore_connections", False)),
    })

    storeys: dict[str, tuple[object, float]] = {}
    for st in building["storeys"]:
        s = ifcopenshell.api.root.create_entity(f, ifc_class="IfcBuildingStorey", name=st["id"])
        s.LongName = st.get("name") or st["id"]
        elevation = float(st.get("elevation", st["void"]["bottom"]))
        s.Elevation = elevation
        s.ObjectPlacement = placement(bldg.ObjectPlacement, (0.0, 0.0, elevation))
        ifcopenshell.api.aggregate.assign_object(f, products=[s], relating_object=bldg)
        p = ifcopenshell.api.pset.add_pset(f, product=s, name="Luna_Storey")
        ifcopenshell.api.pset.edit_pset(f, pset=p, properties={
            "StoreyId": st["id"], "VoidBottomMm": int(st["void"]["bottom"]), "VoidTopMm": int(st["void"]["top"])})
        storeys[st["id"]] = (s, elevation)

    systems: dict[str, object] = {}

    def system_for(name: str, predefined: str):
        if name not in systems:
            s = ifcopenshell.api.system.add_system(f, ifc_class="IfcDistributionSystem")
            s.Name = name
            s.PredefinedType = predefined
            systems[name] = s
        return systems[name]

    def give_box(el, lo, hi, axis: str, storey_id: str) -> None:
        storey, elevation = storeys[storey_id]
        sx, sy, sz = (hi[i] - lo[i] for i in range(3))
        el.ObjectPlacement = placement(storey.ObjectPlacement, (lo[0], lo[1], lo[2] - elevation))
        if axis == "x":
            pos, xdim, ydim, depth = axis3(axis=(1.0, 0.0, 0.0), ref=(0.0, 1.0, 0.0)), sy, sz, sx
        elif axis == "y":
            pos, xdim, ydim, depth = axis3(axis=(0.0, 1.0, 0.0), ref=(0.0, 0.0, 1.0)), sz, sx, sy
        else:
            pos, xdim, ydim, depth = axis3(), sx, sy, sz
        profile = f.createIfcRectangleProfileDef(
            "AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((xdim / 2, ydim / 2)), None),
            float(xdim), float(ydim))
        solid = f.createIfcExtrudedAreaSolid(profile, pos, f.createIfcDirection((0.0, 0.0, 1.0)), float(depth))
        rep = f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [solid])
        ifcopenshell.api.geometry.assign_representation(f, product=el, representation=rep)

    contained: dict[str, list] = {sid: [] for sid in storeys}
    for e in building["elements"]:
        kind = e["kind"]
        cls, predefined = IFC4_CLASS[kind]
        el = ifcopenshell.api.root.create_entity(f, ifc_class=cls, predefined_type=predefined,
                                                 name=e.get("name") or e["id"])
        el.Tag = e["id"]
        axis = e.get("axis") or ("z" if kind == "column" else "x")
        give_box(el, e["box"]["min"], e["box"]["max"], axis, e["storey"])
        if kind in PIPE_KINDS:
            name, sys_type = pipe_systems.get(e["id"]) or PIPE_SYSTEMS.get(e["system"], PIPE_SYSTEMS["plumbing"])
            ifcopenshell.api.system.assign_system(f, products=[el], system=system_for(name, sys_type))
        if kind == "beam" and e.get("openings"):  # web openings the engineer allows, read back by the importer
            op = e["openings"]
            p = ifcopenshell.api.pset.add_pset(f, product=el, name="Luna_Element")
            ifcopenshell.api.pset.edit_pset(f, pset=p, properties={
                "OpeningMaxMm": int(op["max_size_mm"]), "OpeningZoneStartMm": int(op["zone"][0]),
                "OpeningZoneEndMm": int(op["zone"][1])})
        contained[e["storey"]].append(el)
    for c in building.get("context") or []:
        cls, predefined = CONTEXT_CLASS.get(c["kind"], ("IfcWall", None))
        el = ifcopenshell.api.root.create_entity(f, ifc_class=cls, predefined_type=predefined, name=c.get("name"))
        lo, hi = c["box"]["min"], c["box"]["max"]
        sx, sy = hi[0] - lo[0], hi[1] - lo[1]
        give_box(el, lo, hi, "z" if c["kind"] in ("slab", "roof", "stair", "ceiling") else ("x" if sx >= sy else "y"),
                 c["storey"])
        contained[c["storey"]].append(el)
    for sid, products in contained.items():
        if products:
            ifcopenshell.api.spatial.assign_container(f, products=products, relating_structure=storeys[sid][0])
    return f


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build a synthetic IFC file from a Luna scene JSON.")
    ap.add_argument("scene_json")
    ap.add_argument("out_ifc")
    ap.add_argument("--title", default=None, help="IfcProject name (default: the scene title)")
    ap.add_argument("--units", choices=["mm", "m"], default="mm")
    ap.add_argument("--schema", choices=["IFC4", "IFC2X3"], default="IFC4")
    ap.add_argument("--no-shell", action="store_true", help="only the scene elements, no walls/slabs/windows/columns")
    args = ap.parse_args(argv)
    scene = json.loads(Path(args.scene_json).read_text())
    f = scene_to_ifc(scene, title=args.title, units=args.units, schema=args.schema, shell=not args.no_shell)
    out = Path(args.out_ifc)
    out.parent.mkdir(parents=True, exist_ok=True)
    f.write(str(out))
    counts = Counter(p.is_a() for p in f.by_type("IfcElement"))
    detail = ", ".join(f"{n} {c}" for c, n in sorted(counts.items()))
    print(f"wrote {out}: {sum(counts.values())} elements ({detail})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
