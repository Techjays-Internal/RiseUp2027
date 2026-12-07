"""IFC import: scene -> synthetic IFC (scripts/make_sample_ifc.py) -> parse_ifc gives back the same boxes and clashes."""
from __future__ import annotations

import copy
import importlib.util
import json
import random
from pathlib import Path

import ifcopenshell
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import pytest

from luna import geometry
from luna.importers import ImportFailed, ifc, import_file
from luna.importers.ifc import count_clashes, parse_ifc
from luna.scene import SCENES_DIR, list_scene_ids, scene_from_dict

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("make_sample_ifc", ROOT / "scripts" / "make_sample_ifc.py")
make_sample_ifc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(make_sample_ifc)


def _scene(scene_id: str) -> dict:
    return json.loads((SCENES_DIR / f"{scene_id}.json").read_text())


def _ifc(scene: dict, tmp_path: Path, name: str = "model.ifc", **kw) -> bytes:
    path = tmp_path / name
    make_sample_ifc.scene_to_ifc(scene, **kw).write(str(path))
    return path.read_bytes()


def _write(f, tmp_path: Path, name: str = "model.ifc") -> bytes:
    path = tmp_path / name
    f.write(str(path))
    return path.read_bytes()


def _clash_names(scene: dict) -> set[tuple[str, str, str]]:
    s = scene_from_dict(scene)
    return {(c.kind, *sorted((s.elements[c.a].name, s.elements[c.b].name))) for c in geometry.detect(s)}


def _boxes(scene: dict) -> dict[str, tuple]:
    return {e["name"]: (tuple(e["box"]["min"]), tuple(e["box"]["max"])) for e in scene["elements"]}


@pytest.mark.parametrize("scene_id", list_scene_ids())
def test_round_trip_keeps_boxes_and_clashes(scene_id, tmp_path):
    original = _scene(scene_id)
    imp = parse_ifc(_ifc(original, tmp_path), "model.ifc")
    assert imp.source == "ifc"
    assert len(imp.scene["elements"]) == len(original["elements"])
    assert _boxes(imp.scene) == _boxes(original)
    assert {e["name"]: (e["system"], e["kind"]) for e in imp.scene["elements"]} == \
        {e["name"]: (e["system"], e["kind"]) for e in original["elements"]}
    # IFC models skip structure-structure pairs (beams meeting columns); the same settings on the original agree
    assert imp.scene["clash_settings"]["ignore_system_pairs"] == ["structure|structure"]
    assert _clash_names(imp.scene) == _clash_names({**original, "clash_settings": imp.scene["clash_settings"]})


def test_import_file_dispatches_ifc_and_assigns_short_ids(tmp_path):
    imp = import_file("corridor.ifc", _ifc(_scene("S09"), tmp_path, title="Corridor level 3 (IFC)"))
    s = imp.scene
    assert s["id"] == "UPLOAD" and imp.source == "ifc"
    assert s["title"] == "Corridor level 3 (IFC) · corridor.ifc"
    assert "Imported from corridor.ifc (IFC4)" in s["description"]
    ids = {e["name"]: e["id"] for e in s["elements"]}
    assert ids["Steel beam GL-4 (ISMB 450)"] == "B1"
    assert ids["Soil and waste pipe SWP-02 150 dia"] == "G1"
    assert ids["Sprinkler main SM-03 100NB"] == "F1"
    assert ids["Cable tray CT-04 450x100"] == "T1"
    assert {ids["Supply air duct SA-07 800x400"], ids["Return air duct RA-04 700x350"]} == {"D1", "D2"}
    by_id = {e["id"]: e for e in s["elements"]}
    assert by_id["D1"]["can_resize"] and by_id["T1"]["can_resize"] and "can_resize" not in by_id["P1"]
    assert by_id["D1"]["axis"] == "y" and by_id["B1"]["axis"] == "x"
    # void: 50 mm under the lowest service (tray at 2740 -> 2690 -> 2650), up to the beam top
    assert s["void"] == {"bottom": 2650, "top": 3600}
    assert any("ceiling void" in w and "2650-3600" in w for w in imp.warnings)
    assert s["clearance_rules"] == {"electrical|hvac": 50, "electrical|plumbing": 100}


@pytest.mark.parametrize("name, clashes", [("corridor-level3.ifc", 4), ("office-two-ducts.ifc", 3)])
def test_samples_import_with_their_clashes(name, clashes):
    path = ROOT / "samples" / name
    imp = import_file(name, path.read_bytes())
    assert len(geometry.detect(scene_from_dict(imp.scene))) == clashes


@pytest.mark.parametrize("data, message", [
    (b"id,name,system\nB1,beam,structure\n", "Not an IFC file"),
    (b"\x00\x01\x02 binary junk", "Not an IFC file"),
    (b"", "Not an IFC file"),
    (b"PK\x03\x04zipped", ".ifczip"),
    (b"<?xml version='1.0'?><ifcXML/>", "IFC-XML"),
])
def test_non_ifc_is_refused(data, message):
    with pytest.raises(ImportFailed, match=message):
        parse_ifc(data, "model.ifc")
    with pytest.raises(ImportFailed):
        import_file("model.ifc", data)


def test_damaged_step_file_is_refused():
    data = b"ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('NOT_IFC'));\nENDSEC;\nDATA;\n#1=FOO(1);\nENDSEC;\nEND-ISO-10303-21;\n"
    with pytest.raises(ImportFailed):
        parse_ifc(data, "model.ifc")


def test_metre_model_imports_in_mm(tmp_path):
    original = _scene("S09")
    imp = parse_ifc(_ifc(original, tmp_path, units="m"), "metres.ifc")
    assert _boxes(imp.scene) == _boxes(original)
    assert _clash_names(imp.scene) == _clash_names(original)


def test_ifc2x3_flow_segments_are_classified_by_type_and_system(tmp_path):
    original = _scene("S09")
    imp = parse_ifc(_ifc(original, tmp_path, schema="IFC2X3", units="m"), "old.ifc")
    assert "(IFC2X3)" in imp.scene["description"]
    assert {e["name"]: (e["system"], e["kind"]) for e in imp.scene["elements"]} == \
        {e["name"]: (e["system"], e["kind"]) for e in original["elements"]}
    assert _boxes(imp.scene) == _boxes(original)


def test_other_classes_and_tiny_pieces_are_left_out_with_warnings(tmp_path):
    scene = copy.deepcopy(_scene("S08"))
    scene["elements"].append({"id": "X1", "name": "Pipe stub", "system": "plumbing", "kind": "pipe", "axis": "x",
                              "box": {"min": [100, 100, 2800], "max": [140, 140, 2840]}})
    f = make_sample_ifc.scene_to_ifc(scene)
    storey = f.by_type("IfcBuildingStorey")[0]
    extras = [ifcopenshell.api.root.create_entity(f, ifc_class=c, name=f"Extra {c}")
              for c in ("IfcAirTerminal", "IfcDuctFitting", "IfcDuctFitting", "IfcFurniture")]
    ifcopenshell.api.spatial.assign_container(f, products=extras, relating_structure=storey)
    imp = parse_ifc(_write(f, tmp_path), "model.ifc")
    assert len(imp.scene["elements"]) == len(scene["elements"]) - 1
    assert "Pipe stub" not in _boxes(imp.scene)
    text = " | ".join(imp.warnings)
    assert "2 IfcDuctFitting" in text and "1 IfcAirTerminal" in text and "1 IfcFurniture" in text
    assert "smaller than 50 mm in every direction" in text


def test_file_with_only_other_classes_is_refused(tmp_path):
    f = make_sample_ifc.scene_to_ifc({**_scene("S08"), "elements": []})
    storey = f.by_type("IfcBuildingStorey")[0]
    ifcopenshell.api.spatial.assign_container(
        f, products=[ifcopenshell.api.root.create_entity(f, ifc_class="IfcWall")], relating_structure=storey)
    with pytest.raises(ImportFailed, match="No beams, columns, ducts, pipes or cable trays.*1 IfcWall"):
        parse_ifc(_write(f, tmp_path), "walls.ifc")


def test_touching_segments_of_one_run_are_joined(tmp_path):
    scene = copy.deepcopy(_scene("S08"))
    d1 = next(e for e in scene["elements"] if e["id"] == "D1")  # runs along y from 0 to 7500
    second = copy.deepcopy(d1)
    second.update(id="D9", name="Supply air duct SA-03 part 2")
    d1["box"]["max"][1] = 4000
    second["box"]["min"][1] = 4000
    scene["elements"].append(second)
    imp = parse_ifc(_ifc(scene, tmp_path), "model.ifc")
    ducts = [e for e in imp.scene["elements"] if e["name"].startswith("Supply air duct SA-03")]
    assert len(ducts) == 1 and ducts[0]["box"]["min"][1] == 0 and ducts[0]["box"]["max"][1] == 7500
    assert any("Joined 2 straight segments" in w and "1 run" in w for w in imp.warnings)


def test_duplicate_names_get_the_id(tmp_path):
    scene = copy.deepcopy(_scene("S08"))
    for e in scene["elements"]:
        if e["kind"] == "duct":
            e["name"] = "Duct"
    imp = parse_ifc(_ifc(scene, tmp_path), "model.ifc")
    assert {e["name"] for e in imp.scene["elements"] if e["kind"] == "duct"} == {"Duct (D1)", "Duct (D2)"}


def test_too_many_elements_is_refused(tmp_path, monkeypatch):
    data = _ifc(_scene("S09"), tmp_path)
    monkeypatch.setattr(ifc, "EARLY_LIMIT", 5)
    with pytest.raises(ImportFailed, match="8 beams, columns, ducts, pipes and cable trays"):
        parse_ifc(data, "model.ifc")
    monkeypatch.setattr(ifc, "EARLY_LIMIT", 100)
    monkeypatch.setattr(ifc, "MAX_ELEMENTS", 5)
    with pytest.raises(ImportFailed, match="up to 5"):
        parse_ifc(data, "model.ifc")


def test_fallback_box_matches_the_shape(tmp_path):
    original = _scene("S09")
    for units, scale in (("mm", 1.0), ("m", 1000.0)):
        path = tmp_path / f"fallback-{units}.ifc"
        make_sample_ifc.scene_to_ifc(original, units=units).write(str(path))
        f = ifcopenshell.open(str(path))
        want = _boxes(original)
        for el in f.by_type("IfcElement"):
            lo, hi = ifc._fallback_box(el, scale)
            assert (tuple(round(v) for v in lo), tuple(round(v) for v in hi)) == want[el.Name]


@pytest.mark.parametrize("text, service", [
    ("Soil and waste", "drainage"), ("STORMWATER", "drainage"), ("Sanitary", "drainage"),
    ("Sprinkler", "fire"), ("FIREPROTECTION", "fire"),
    ("Domestic hot water", "plumbing"), ("DOMESTICCOLDWATER", "plumbing"),
    ("Chilled water", "hvac"), ("Heating hot water", "hvac"), ("Condenser water", "hvac"),
    ("Pipe Types:Standard", None),
])
def test_pipe_service_words(text, service):
    assert ifc._pipe_service(ifc._letters(text)) == service


def test_clash_count_matches_detect():
    rng = random.Random(3)
    systems = ["structure", "hvac", "plumbing", "electrical", "fire", "drainage"]
    elements = []
    for n in range(80):
        lo = [rng.randint(0, 5000), rng.randint(0, 5000), rng.randint(2700, 3400)]
        hi = [lo[0] + rng.randint(20, 1500), lo[1] + rng.randint(20, 1500), lo[2] + rng.randint(20, 300)]
        system = rng.choice(systems)
        elements.append({"id": f"E{n}", "name": f"E{n}", "system": system, "kind": "beam" if system == "structure" else "pipe",
                         "box": {"min": lo, "max": hi}})
    scene = {"id": "R", "void": {"bottom": 2700, "top": 3600}, "default_clearance_mm": 25,
             "clearance_rules": {"electrical|hvac": 50, "electrical|plumbing": 100}, "elements": elements}
    detected = len(geometry.detect(scene_from_dict(scene)))
    assert detected > 0
    assert count_clashes(elements, 25, scene["clearance_rules"]) == detected


@pytest.mark.parametrize("schema", ["IFC4", "IFC2X3"])
def test_building_shell_becomes_context_and_keeps_the_clashes(tmp_path, schema):
    original = _scene("S09")
    imp = parse_ifc(_ifc(original, tmp_path, shell=True, schema=schema), "shell.ifc")
    context = imp.scene["context"]
    kinds = {c["kind"] for c in context}
    assert {"wall", "slab", "window", "ceiling"} <= kinds
    assert sum(c["kind"] == "wall" for c in context) == 4
    slab_above = next(c for c in context if c["name"] == "Slab above (next level)")
    assert slab_above["box"]["min"][2] == original["void"]["top"]
    # the column grid is real structure (checked), kept clear of everything, so the scene's clashes are unchanged
    columns = [e for e in imp.scene["elements"] if e["kind"] == "column"]
    assert columns and len(imp.scene["elements"]) == len(original["elements"]) + len(columns)
    assert _clash_names(imp.scene) == _clash_names(original)
    assert any("as building context in the 3D view" in w for w in imp.warnings)
    assert not any("IfcWall" in w for w in imp.warnings)


def test_context_is_capped_largest_first(tmp_path, monkeypatch):
    monkeypatch.setattr(ifc, "MAX_CONTEXT", 3)
    imp = parse_ifc(_ifc(_scene("S09"), tmp_path, shell=True), "shell.ifc")
    assert {c["name"] for c in imp.scene["context"]} >= {"Slab above (next level)", "Floor slab"}  # the biggest
    assert len(imp.scene["context"]) == 3
    assert any("shows the 3 largest" in w for w in imp.warnings)


def test_structure_and_mep_models_merge_into_one_scene(tmp_path):
    from luna.importers import finish
    from luna.importers.ifc import merge_imports

    original = _scene("S09")
    structure = {**original, "elements": [e for e in original["elements"] if e["system"] == "structure"]}
    services = {**original, "elements": [e for e in original["elements"] if e["system"] != "structure"]}
    imps = [parse_ifc(_ifc(structure, tmp_path, "str.ifc", title="Corridor STR"), "str.ifc"),
            parse_ifc(_ifc(services, tmp_path, "mep.ifc", title="Corridor MEP"), "mep.ifc")]
    merged = merge_imports(imps)
    merged = finish(merged.scene, merged.warnings, merged.source)
    assert merged.scene["title"] == "Corridor STR · str.ifc + Corridor MEP · mep.ifc"
    assert len(merged.scene["elements"]) == len(original["elements"])
    assert _boxes(merged.scene) == _boxes(original)
    assert _clash_names(merged.scene) == _clash_names(original)  # includes the beam x duct clash across the files
    assert merged.scene["void"] == {"bottom": 2650, "top": 3600}
    ids = sorted(e["id"] for e in merged.scene["elements"])
    assert ids == sorted(["B1", "D1", "D2", "P1", "P2", "G1", "F1", "T1"])


def test_when_the_geometry_kernel_fails_boxes_come_from_placements(tmp_path, monkeypatch):
    original = _scene("S09")
    monkeypatch.setattr(ifc, "_shape_boxes", lambda f, elements: {})
    imp = parse_ifc(_ifc(original, tmp_path), "model.ifc")
    assert _boxes(imp.scene) == _boxes(original)
    assert any("could not be read" in w and "placement" in w for w in imp.warnings)


def _modelled_like_a_design_tool(tmp_path: Path) -> bytes:
    """I-section column and beam, round pipe in a heating system, duct geometry mapped from its type and split into two
    touching segments, a purlin and a post (IfcMember), a riser, a pipe drawn only as an axis line, a fitting, a site
    500 km from the origin and a placeholder project name."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.project
    import ifcopenshell.api.system
    import ifcopenshell.api.type
    import ifcopenshell.api.unit

    api = ifcopenshell.api
    f = api.project.create_file(version="IFC4")
    project = api.root.create_entity(f, ifc_class="IfcProject", name="Project Name")
    api.unit.assign_unit(f, units=[api.unit.add_si_unit(f, unit_type="LENGTHUNIT", prefix="MILLI")])
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=model)
    axis_ctx = api.context.add_context(f, context_type="Model", context_identifier="Axis", target_view="GRAPH_VIEW", parent=model)
    site = api.root.create_entity(f, ifc_class="IfcSite", name="Site")
    building = api.root.create_entity(f, ifc_class="IfcBuilding", name="Hospital block C")
    storey = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name="L3")
    api.aggregate.assign_object(f, products=[site], relating_object=project)
    api.aggregate.assign_object(f, products=[building], relating_object=site)
    api.aggregate.assign_object(f, products=[storey], relating_object=building)

    def pt(*c):
        return f.createIfcCartesianPoint([float(v) for v in c])

    def a3(loc=(0, 0, 0), axis=None, ref=None):
        return f.createIfcAxis2Placement3D(pt(*loc), f.createIfcDirection(axis) if axis else None,
                                           f.createIfcDirection(ref) if ref else None)

    site.ObjectPlacement = f.createIfcLocalPlacement(None, a3((512_000_000, 4_100_000_000, 0)))
    building.ObjectPlacement = f.createIfcLocalPlacement(site.ObjectPlacement, a3())
    storey.ObjectPlacement = f.createIfcLocalPlacement(building.ObjectPlacement, a3((0, 0, 8000)))

    def product(cls, name, loc, items, rep_type="SweptSolid", ctx=None, ident="Body"):
        el = api.root.create_entity(f, ifc_class=cls, name=name)
        el.ObjectPlacement = f.createIfcLocalPlacement(storey.ObjectPlacement, a3(loc))
        if items:
            rep = f.createIfcShapeRepresentation(ctx or body, ident, rep_type, items)
            api.geometry.assign_representation(f, product=el, representation=rep)
        api.spatial.assign_container(f, products=[el], relating_structure=storey)
        return el

    def extrude(profile, depth, axis=None, ref=None):
        return f.createIfcExtrudedAreaSolid(profile, a3((0, 0, 0), axis, ref), f.createIfcDirection((0.0, 0.0, 1.0)), float(depth))

    def rect(x, y):
        return f.createIfcRectangleProfileDef("AREA", None, None, float(x), float(y))

    along_x, along_y = ((1.0, 0, 0), (0, 1.0, 0)), ((0, 1.0, 0), (0, 0, 1.0))
    product("IfcColumn", "Column C3", (0, 0, 0),
            [extrude(f.createIfcIShapeProfileDef("AREA", None, None, 254.0, 260.0, 8.6, 14.2, 10.0), 3600)])
    product("IfcBeam", "Beam GL-2", (0, 2000, 3370),
            [extrude(f.createIfcIShapeProfileDef("AREA", None, None, 190.0, 460.0, 9.0, 14.5, 10.0), 9000, *along_x)])
    product("IfcMember", "Purlin P1", (0, 5000, 3300), [extrude(rect(100, 200), 6000, *along_x)])
    product("IfcMember", "Post", (3000, 5000, 0), [extrude(rect(100, 100), 3000)])
    heating = api.system.add_system(f, ifc_class="IfcDistributionSystem")
    heating.Name, heating.PredefinedType = "LTHW flow", "HEATING"
    pipe = product("IfcPipeSegment", "Pipe Types:Standard:101", (500, 0, 3000),
                   [extrude(f.createIfcCircleProfileDef("AREA", None, None, 50.0), 7000, *along_y)])
    api.system.assign_system(f, products=[pipe], system=heating)
    duct_type = api.root.create_entity(f, ifc_class="IfcDuctSegmentType", name="Rect duct 400x300",
                                       predefined_type="RIGIDSEGMENT")
    rmap = f.createIfcRepresentationMap(
        a3(), f.createIfcShapeRepresentation(body, "Body", "SweptSolid", [extrude(rect(400, 300), 2000, *along_x)]))
    duct_type.RepresentationMaps = [rmap]
    for i in range(2):
        op = f.createIfcCartesianTransformationOperator3D(None, None, pt(0, 0, 0), None, None)
        duct = product("IfcDuctSegment", "Duct 400x300", (1000 + 2000 * i, 3000, 3000), [f.createIfcMappedItem(rmap, op)],
                       rep_type="MappedRepresentation")
        api.type.assign_type(f, related_objects=[duct], relating_type=duct_type)
    product("IfcDuctSegment", "Riser R1", (8000, 8000, 0), [extrude(rect(400, 400), 3600)])
    product("IfcPipeSegment", "Axis only pipe", (0, 0, 2900), [f.createIfcPolyline([pt(0, 0, 0), pt(3000, 0, 0)])],
            rep_type="Curve3D", ctx=axis_ctx, ident="Axis")
    product("IfcPipeFitting", "Elbow", (0, 0, 0), [])
    return _write(f, tmp_path, "design-tool.ifc")


def test_model_from_a_design_tool(tmp_path):
    imp = parse_ifc(_modelled_like_a_design_tool(tmp_path), "design-tool.ifc")
    s = imp.scene
    el = {e["name"]: e for e in s["elements"]}
    assert s["title"] == "Hospital block C · design-tool.ifc"  # "Project Name" is a placeholder
    assert set(el) == {"Column C3", "Beam GL-2", "Purlin P1", "Pipe Types:Standard:101", "Duct 400x300", "Riser R1",
                       "Axis only pipe"}
    # moved from 512 km / 4100 km to near the origin by whole metres; heights keep the +8 m storey
    sx, sy = el["Beam GL-2"]["box"]["min"][0], el["Pipe Types:Standard:101"]["box"]["min"][1]
    assert 0 <= sx < 10_000 and 0 <= sy < 10_000 and sx % 1000 == 0 and sy % 1000 == 0
    assert el["Beam GL-2"]["box"] == {"min": [sx, sy + 1905, 11140], "max": [sx + 9000, sy + 2095, 11600]}
    assert el["Column C3"]["box"] == {"min": [sx - 127, sy - 130, 8000], "max": [sx + 127, sy + 130, 11600]}
    assert (el["Column C3"]["kind"], el["Column C3"]["axis"]) == ("column", "z")
    assert (el["Purlin P1"]["kind"], el["Purlin P1"]["axis"]) == ("beam", "x")  # horizontal member -> beam
    assert (el["Pipe Types:Standard:101"]["system"], el["Pipe Types:Standard:101"]["kind"]) == ("hvac", "pipe")
    assert el["Pipe Types:Standard:101"]["box"] == {"min": [sx + 450, sy, 10950], "max": [sx + 550, sy + 7000, 11050]}
    assert el["Duct 400x300"]["box"] == {"min": [sx + 1000, sy + 2800, 10850], "max": [sx + 5000, sy + 3200, 11150]}
    assert el["Duct 400x300"]["id"] == "D1" and el["Duct 400x300"]["can_resize"] is True
    assert (el["Riser R1"]["axis"], el["Riser R1"]["can_resize"]) == ("z", False)
    assert el["Axis only pipe"]["box"]["max"][1] - el["Axis only pipe"]["box"]["min"][1] == 5  # padded line
    assert s["void"] == {"bottom": 10800, "top": 11600}  # the riser does not drag the void down to the floor
    text = " | ".join(imp.warnings)
    for part in ("1 IfcPipeFitting", "1 IfcMember", "Joined 2 straight segments", "padded to 5 mm",
                 "could not be read", "far from the origin", "no clearance rules"):
        assert part in text
