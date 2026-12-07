"""A whole building (parking to roof) in one file: storeys in JSON, CSV and IFC, and the split into one scene per storey."""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from luna import geometry
from luna.importers import ImportFailed, building, finish, import_file
from luna.importers.building import split_building
from luna.importers.ifc import parse_ifc
from luna.scene import scene_from_dict


def _el(eid, name, system, kind, axis, lo, hi, storey, **extra):
    return {"id": eid, "name": name, "system": system, "kind": kind, "axis": axis,
            "box": {"min": lo, "max": hi}, "storey": storey, **extra}


BUILDING = {
    "title": "Northgate Tower (synthetic)",
    "description": "Three storeys of a synthetic tower.",
    "default_clearance_mm": 25,
    "clearance_rules": {"electrical|hvac": 50, "electrical|plumbing": 100},
    "clash_settings": {"ignore_system_pairs": ["structure|structure"], "ignore_connections": True},
    "storeys": [
        {"id": "B1", "name": "Basement car park", "elevation": -3600, "void": {"bottom": -1350, "top": -450}},
        {"id": "G", "name": "Ground floor lobby and retail", "elevation": 0, "void": {"bottom": 3300, "top": 4200}},
        {"id": "L1", "name": "Level 1 offices", "elevation": 4500, "void": {"bottom": 7800, "top": 8700}},
    ],
    "elements": [
        # B1: the duct runs through the beam (a clash)
        _el("B1A", "RC beam B1 GL-A", "structure", "beam", "x", [0, 4800, -1100], [9000, 5200, -450], "B1"),
        _el("D1", "Jet-fan duct", "hvac", "duct", "y", [4200, 0, -1000], [4800, 9000, -600], "B1", can_resize=True),
        # a riser that starts in B1 and rises through the G and L1 voids
        _el("R1", "Supply riser SR-1", "hvac", "duct", "z", [7000, 7000, -3600], [7400, 7400, 8700], "B1"),
        # G: the tray crosses the riser (a clash that only shows in G's scene)
        _el("GA", "Steel beam G GL-A", "structure", "beam", "x", [0, 4800, 3750], [9000, 5000, 4200], "G"),
        _el("T1", "Cable tray CT-1", "electrical", "tray", "x", [0, 7100, 3700], [9000, 7300, 3800], "G"),
        _el("P1", "Domestic water DCW-1", "plumbing", "pipe", "x", [0, 2000, 3350], [9000, 2100, 3450], "G"),
        # L1: clear
        _el("LA", "Steel beam L1 GL-A", "structure", "beam", "x", [0, 4800, 8250], [9000, 5000, 8700], "L1"),
        _el("P2", "Sprinkler main SM-1", "fire", "sprinkler_main", "x", [0, 1000, 7900], [9000, 1100, 8000], "L1"),
    ],
    "context": [
        {"kind": "slab", "name": "Ground floor slab", "box": {"min": [-500, -500, -250], "max": [9500, 9500, 0]}, "storey": "G"},
        {"kind": "slab", "name": "Level 1 slab", "box": {"min": [-500, -500, 4200], "max": [9500, 9500, 4500]}, "storey": "L1"},
        {"kind": "wall", "name": "Core wall", "box": {"min": [0, 0, -3600], "max": [200, 3000, 8700]}, "storey": "NOPE"},
    ],
}


def _building() -> dict:
    return copy.deepcopy(BUILDING)


def _import_json(scene: dict, name: str = "tower.json"):
    return import_file(name, json.dumps(scene).encode())


def _clash_names(scene: dict) -> set[tuple[str, str]]:
    s = scene_from_dict(scene)
    return {tuple(sorted((s.elements[c.a].name, s.elements[c.b].name))) for c in geometry.detect(s)}


# ------------------------------------------------------------------ JSON


def test_building_json_round_trip():
    imp = _import_json(_building())
    s = imp.scene
    assert imp.source == "json" and s["id"] == "UPLOAD" and "void" not in s
    assert [st["id"] for st in s["storeys"]] == ["B1", "G", "L1"]
    assert s["storeys"][0] == {"id": "B1", "name": "Basement car park", "elevation": -3600,
                               "void": {"bottom": -1350, "top": -450}}
    assert {e["id"]: e["storey"] for e in s["elements"]} == {e["id"]: e["storey"] for e in BUILDING["elements"]}
    assert s["clash_settings"] == {"ignore_system_pairs": ["structure|structure"], "ignore_connections": True}
    by_name = {c["name"]: c for c in s["context"]}
    assert by_name["Ground floor slab"]["storey"] == "G"
    assert "storey" not in by_name["Core wall"]  # an unknown storey is dropped from a context item, the item stays
    again = _import_json(json.loads(json.dumps(s)))
    assert again.scene == s


def test_scene_without_storeys_is_unchanged():
    scene = json.loads(Path("scenes/S09.json").read_text())
    imp = _import_json(scene, "S09.json")
    assert "storeys" not in imp.scene and imp.scene["void"] == scene["void"]


@pytest.mark.parametrize("change, message", [
    (lambda b: b["elements"][1].update(storey="L9"), r"element 2 \(D1\): storey L9 is not one of the building's storeys \(B1, G, L1\)"),
    (lambda b: b["elements"][1].pop("storey"), r"element 2 \(D1\): every element of a building needs a storey"),
    (lambda b: b["storeys"][1].update(id="B1"), r"storey 2 \(B1\): storey id B1 is used twice"),
    (lambda b: b["storeys"][0].update(id="Level-1"), r"storey 1 \(Level-1\): id must be 1-6 letters or digits"),
    (lambda b: b["storeys"][0].update(id="BASEMENT1"), r"id must be 1-6 letters or digits"),
    (lambda b: b["storeys"][2].update(void={"bottom": 8700, "top": 7800}), r"storey 3 \(L1\): the void bottom must be below"),
    (lambda b: b["storeys"][2].pop("void"), r"storey 3 \(L1\): void must be"),
    (lambda b: b["storeys"][0].update(elevation="low"), r"storey 1 \(B1\): elevation must be a number"),
    (lambda b: b.update(storeys={"B1": {}}), r'"storeys" must be a list'),
    (lambda b: b["elements"][2].update(id="D1"), r"id D1 is used twice"),  # ids are unique across the building
])
def test_bad_building_says_what_to_fix(change, message):
    bad = _building()
    change(bad)
    with pytest.raises(ImportFailed, match=message):
        _import_json(bad)


def test_storey_without_elements_is_left_out_with_a_warning():
    b = _building()
    b["storeys"].append({"id": "RF", "name": "Roof", "elevation": 9000, "void": {"bottom": 9000, "top": 9500}})
    imp = _import_json(b)
    assert [st["id"] for st in imp.scene["storeys"]] == ["B1", "G", "L1"]
    assert any("no elements of their own" in w and "RF (Roof)" in w for w in imp.warnings)


def test_each_storey_must_be_a_valid_scene_on_its_own(monkeypatch):
    b = _building()
    b["elements"][1]["kind"] = "blob"
    with pytest.raises(ImportFailed, match="kind must be one of"):
        _import_json(b)
    monkeypatch.setattr("luna.importers.MAX_ELEMENTS", 2)  # per storey; the building as a whole may have more
    with pytest.raises(ImportFailed, match=r"Storey B1 \(Basement car park\) has 3 elements; Luna takes up to 2 per storey"):
        _import_json(_building())


def test_service_context_items_keep_their_details():
    b = _building()
    b["context"].append({"kind": "service", "system": "hvac", "element_kind": "duct", "axis": "x", "name": "Other duct",
                         "box": {"min": [0, 0, 0], "max": [10, 10, 10]}, "storey": "L1"})
    b["context"].append({"kind": "structure", "system": "nonsense", "element_kind": "blob", "axis": "q", "name": "Odd",
                         "box": {"min": [0, 0, 0], "max": [10, 10, 10]}})
    ctx = {c["name"]: c for c in _import_json(b).scene["context"]}
    assert ctx["Other duct"] == {"kind": "service", "system": "hvac", "element_kind": "duct", "axis": "x",
                                 "name": "Other duct", "box": {"min": [0, 0, 0], "max": [10, 10, 10]}, "storey": "L1"}
    assert ctx["Odd"] == {"kind": "structure", "name": "Odd", "box": {"min": [0, 0, 0], "max": [10, 10, 10]}}


# ------------------------------------------------------------------ split_building


def _parts() -> dict[str, dict]:
    return {p["storey"]: p for p in split_building(_import_json(_building()).scene)}


def test_split_gives_one_valid_scene_per_storey_in_order():
    parts = split_building(_import_json(_building()).scene)
    assert [p["storey"] for p in parts] == ["B1", "G", "L1"]
    b1 = parts[0]
    assert (b1["storey_name"], b1["elevation"]) == ("Basement car park", -3600)
    s = b1["scene"]
    assert s["title"] == "Northgate Tower (synthetic) · Basement car park"
    assert s["void"] == {"bottom": -1350, "top": -450}
    assert s["clearance_rules"] == BUILDING["clearance_rules"] and s["default_clearance_mm"] == 25
    assert s["clash_settings"] == {"ignore_system_pairs": ["structure|structure"], "ignore_connections": True}
    for p in parts:
        scene_from_dict(p["scene"])  # each is an ordinary scene


def test_risers_appear_in_every_storey_they_cross():
    parts = _parts()
    ids = {sid: [e["id"] for e in p["scene"]["elements"]] for sid, p in parts.items()}
    assert ids["B1"] == ["B1A", "D1", "R1"]
    assert ids["G"] == ["R1", "GA", "T1", "P1"]  # R1 keeps its id
    assert ids["L1"] == ["R1", "LA", "P2"]
    riser = next(e for e in parts["G"]["scene"]["elements"] if e["id"] == "R1")
    assert riser["storey"] == "B1"


def test_clashes_are_found_per_storey():
    parts = _parts()
    pairs = {sid: {tuple(sorted((c.a, c.b))) for c in geometry.detect(scene_from_dict(p["scene"]))}
             for sid, p in parts.items()}
    assert ("B1A", "D1") in pairs["B1"]
    assert ("R1", "T1") in pairs["G"]  # the riser met in the ground floor void
    assert pairs["L1"] == set()


def test_context_holds_the_architecture_and_the_other_storeys_elements():
    parts = _parts()
    ctx = parts["B1"]["scene"]["context"]
    assert [c["name"] for c in ctx[:3]] == ["Ground floor slab", "Level 1 slab", "Core wall"]  # architecture first
    others = {c["name"]: c for c in ctx[3:]}
    assert set(others) == {"Steel beam G GL-A", "Cable tray CT-1", "Domestic water DCW-1", "Steel beam L1 GL-A",
                           "Sprinkler main SM-1"}  # R1 is in B1's own scene, so not context
    assert others["Cable tray CT-1"] == {"kind": "service", "system": "electrical", "element_kind": "tray", "axis": "x",
                                         "name": "Cable tray CT-1", "storey": "G",
                                         "box": {"min": [0, 7100, 3700], "max": [9000, 7300, 3800]}}
    assert others["Steel beam L1 GL-A"]["kind"] == "structure"
    assert list(others)[:3] == ["Steel beam G GL-A", "Cable tray CT-1", "Domestic water DCW-1"]  # nearest storey first
    l1 = {c["name"]: c for c in parts["L1"]["scene"]["context"]}
    assert "Jet-fan duct" in l1 and "Supply riser SR-1" not in l1 and l1["Jet-fan duct"]["storey"] == "B1"


def test_context_is_capped_with_architecture_first(monkeypatch):
    monkeypatch.setattr(building, "MAX_CONTEXT", 4)
    ctx = _parts()["B1"]["scene"]["context"]
    assert [c["kind"] for c in ctx] == ["slab", "slab", "wall", "structure"]


def test_split_slices_are_independent_copies():
    scene = _import_json(_building()).scene
    before = copy.deepcopy(scene)
    parts = split_building(scene)
    parts[1]["scene"]["elements"][0]["box"]["min"][0] = -99
    assert scene == before


# ------------------------------------------------------------------ CSV


CSV = """# title: Northgate Tower (CSV)
# clearance_rule: electrical|hvac=50
# storey: B1 | Basement car park | void -1350..-450 | elevation -3600
# storey: G | Ground floor lobby | void 3300..4200 | elevation 0
id,name,system,kind,axis,min_x,min_y,min_z,max_x,max_y,max_z,storey
B1A,RC beam B1 GL-A,structure,beam,x,0,4800,-1100,9000,5200,-450,B1
D1,Jet-fan duct,hvac,duct,y,4200,0,-1000,4800,9000,-600,B1
R1,Supply riser SR-1,hvac,duct,z,7000,7000,-3600,7400,7400,4200,B1
T1,Cable tray CT-1,electrical,tray,x,0,7100,3700,9000,7300,3800,G
"""


def test_csv_with_storeys():
    imp = import_file("tower.csv", CSV.encode())
    s = imp.scene
    assert s["title"] == "Northgate Tower (CSV)" and "void" not in s
    assert s["storeys"] == [
        {"id": "B1", "name": "Basement car park", "elevation": -3600, "void": {"bottom": -1350, "top": -450}},
        {"id": "G", "name": "Ground floor lobby", "elevation": 0, "void": {"bottom": 3300, "top": 4200}},
    ]
    assert {e["id"]: e["storey"] for e in s["elements"]} == {"B1A": "B1", "D1": "B1", "R1": "B1", "T1": "G"}
    g = next(p for p in split_building(s) if p["storey"] == "G")
    assert [e["id"] for e in g["scene"]["elements"]] == ["R1", "T1"]


def test_csv_storey_lines_are_flexible():
    text = CSV.replace("# storey: G | Ground floor lobby | void 3300..4200 | elevation 0",
                       "# Storey: G | void: 3300 to 4200")
    s = import_file("tower.csv", text.encode()).scene
    assert s["storeys"][1] == {"id": "G", "name": "G", "void": {"bottom": 3300, "top": 4200}}


@pytest.mark.parametrize("bad, message", [
    ("\n".join(line for line in CSV.splitlines() if not line.startswith("# storey")), "has a storey column"),
    (CSV.replace("| void 3300..4200 ", ""), "storey G: needs its ceiling void"),
    (CSV.replace("void 3300..4200", "void 3300..lots"), "storey G: void must look like"),
    (CSV.replace("elevation -3600", "elevation deep"), "storey B1: elevation must be a number"),
    (CSV.replace(",x,0,7100,3700,9000,7300,3800,G", ",x,0,7100,3700,9000,7300,3800,L7"), "storey L7 is not one of"),
    (CSV.replace(",x,0,7100,3700,9000,7300,3800,G", ",x,0,7100,3700,9000,7300,3800,"), "needs a storey"),
])
def test_bad_csv_building_says_what_to_fix(bad, message):
    with pytest.raises(ImportFailed, match=message):
        import_file("tower.csv", bad.encode())


# ------------------------------------------------------------------ IFC


def _two_storey_ifc(tmp_path: Path, schema: str = "IFC4") -> bytes:
    """Basement 1 at -3600 and Ground Floor at 0, each with services and a beam; a riser from the basement up through the
    ground floor void; a pipe contained in a space of the ground floor; a column not on any storey; slabs."""
    import ifcopenshell.api.aggregate
    import ifcopenshell.api.context
    import ifcopenshell.api.geometry
    import ifcopenshell.api.project
    import ifcopenshell.api.root
    import ifcopenshell.api.spatial
    import ifcopenshell.api.unit

    api = ifcopenshell.api
    f = api.project.create_file(version=schema)
    if schema == "IFC2X3":
        org = f.createIfcOrganization(None, "Luna")
        f.createIfcPersonAndOrganization(f.createIfcPerson(None, "Test", "Luna"), org)
        f.createIfcApplication(org, "0.1", "Luna test", "luna-test")
    project = api.root.create_entity(f, ifc_class="IfcProject", name="Northgate Tower")
    api.unit.assign_unit(f, units=[api.unit.add_si_unit(f, unit_type="LENGTHUNIT", prefix="MILLI")])
    model = api.context.add_context(f, context_type="Model")
    body = api.context.add_context(f, context_type="Model", context_identifier="Body", target_view="MODEL_VIEW", parent=model)

    def place(rel=None, z=0.0, xy=(0.0, 0.0)):
        return f.createIfcLocalPlacement(rel, f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((float(xy[0]), float(xy[1]), float(z))), None, None))

    site = api.root.create_entity(f, ifc_class="IfcSite", name="Site")
    bldg = api.root.create_entity(f, ifc_class="IfcBuilding", name="Tower")
    site.ObjectPlacement = place()
    bldg.ObjectPlacement = place(site.ObjectPlacement)
    api.aggregate.assign_object(f, products=[site], relating_object=project)
    api.aggregate.assign_object(f, products=[bldg], relating_object=site)
    storeys = {}
    for name, z in (("Ground Floor", 0.0), ("Basement 1", -3600.0)):  # file order is not height order
        st = api.root.create_entity(f, ifc_class="IfcBuildingStorey", name=name)
        st.Elevation = z
        st.ObjectPlacement = place(bldg.ObjectPlacement, z)
        api.aggregate.assign_object(f, products=[st], relating_object=bldg)
        storeys[name] = st
    space = api.root.create_entity(f, ifc_class="IfcSpace", name="Lobby")
    space.ObjectPlacement = place(storeys["Ground Floor"].ObjectPlacement)
    api.aggregate.assign_object(f, products=[space], relating_object=storeys["Ground Floor"])

    def box(cls, name, lo, hi, container=None, predefined=None):
        el = api.root.create_entity(f, ifc_class=cls, name=name, predefined_type=predefined)
        el.ObjectPlacement = place(None, lo[2], lo[:2])  # absolute placement at the box's min corner
        sx, sy, sz = (hi[i] - lo[i] for i in range(3))
        profile = f.createIfcRectangleProfileDef(
            "AREA", None, f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((sx / 2, sy / 2)), None), float(sx), float(sy))
        solid = f.createIfcExtrudedAreaSolid(profile, f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None),
                                             f.createIfcDirection((0.0, 0.0, 1.0)), float(sz))
        api.geometry.assign_representation(f, product=el, representation=f.createIfcShapeRepresentation(
            body, "Body", "SweptSolid", [solid]))
        if container is not None:
            api.spatial.assign_container(f, products=[el], relating_structure=container)
        return el

    b1, gf = storeys["Basement 1"], storeys["Ground Floor"]
    duct = "IfcDuctSegment" if schema == "IFC4" else "IfcFlowSegment"
    box("IfcBeam", "RC beam B1 GL-A", [0, 4800, -1100], [9000, 5200, -450], b1)
    box(duct, "Jet-fan supply duct", [4200, 0, -1000], [4800, 9000, -600], b1)
    box(duct, "Supply air riser SR-1", [7000, 7000, -3600], [7400, 7400, 3800], b1)
    box("IfcBeam", "Steel beam G GL-A", [0, 4800, 3550], [9000, 5000, 4000], gf)
    box("IfcCableCarrierSegment" if schema == "IFC4" else "IfcFlowSegment", "Cable tray CT-1",
        [0, 7100, 3600], [9000, 7300, 3700], gf)
    box("IfcPipeSegment" if schema == "IFC4" else "IfcFlowSegment", "Domestic cold water pipe",
        [0, 2000, 3300], [9000, 2100, 3400], space)  # in a space of the ground floor
    box("IfcColumn", "Column C1 (not on a storey)", [100, 100, 0], [400, 400, 3550])
    box("IfcSlab", "Ground floor slab", [-500, -500, -250], [9500, 9500, 0], gf, "FLOOR")
    box("IfcSlab", "Roof slab", [-500, -500, 4000], [9500, 9500, 4300], gf, "ROOF")
    path = tmp_path / f"tower-{schema}.ifc"
    f.write(str(path))
    return path.read_bytes()


@pytest.mark.parametrize("schema", ["IFC4", "IFC2X3"])
def test_ifc_with_two_storeys_becomes_a_building(tmp_path, schema):
    imp = import_file("tower.ifc", _two_storey_ifc(tmp_path, schema))
    s = imp.scene
    assert "void" not in s
    assert s["storeys"] == [
        # B1: 50 mm under the duct (-1000), up to the underside of the ground floor slab
        {"id": "B1", "name": "Basement 1", "elevation": -3600, "void": {"bottom": -1050, "top": -250}},
        # GF: 50 mm under the pipe (3300), up to the underside of the roof slab
        {"id": "GF", "name": "Ground Floor", "elevation": 0, "void": {"bottom": 3250, "top": 4000}},
    ]
    storey = {e["name"]: e["storey"] for e in s["elements"]}
    assert storey == {"RC beam B1 GL-A": "B1", "Jet-fan supply duct": "B1", "Supply air riser SR-1": "B1",
                      "Steel beam G GL-A": "GF", "Cable tray CT-1": "GF", "Domestic cold water pipe": "GF",
                      "Column C1 (not on a storey)": "GF"}
    assert {c["name"]: c.get("storey") for c in s["context"]} == {"Ground floor slab": "GF", "Roof slab": "GF"}
    assert any("not on a storey" in w and "Column C1" in w for w in imp.warnings)
    assert any("2 storeys" in w and "B1 -1050 to -250 mm" in w for w in imp.warnings)
    assert "2 storeys: B1, GF." in s["description"]

    parts = {p["storey"]: p for p in split_building(s)}
    names = {sid: {e["name"] for e in p["scene"]["elements"]} for sid, p in parts.items()}
    assert "Supply air riser SR-1" in names["GF"]  # the riser crosses the ground floor void
    clashes = {sid: _clash_names(p["scene"]) for sid, p in parts.items()}
    assert ("Jet-fan supply duct", "RC beam B1 GL-A") in clashes["B1"]
    assert ("Cable tray CT-1", "Supply air riser SR-1") in clashes["GF"]


def test_ifc_with_one_storey_is_an_ordinary_scene(tmp_path):
    imp = parse_ifc(Path("samples/corridor-level3.ifc").read_bytes(), "corridor-level3.ifc")
    assert "storeys" not in imp.scene and "void" in imp.scene
    assert all("storey" not in e for e in imp.scene["elements"])


def test_finish_accepts_a_building_dict_directly():
    imp = finish(_building(), [], "json")
    assert [st["id"] for st in imp.scene["storeys"]] == ["B1", "G", "L1"]


def test_building_upload_makes_one_scene_per_storey_and_removes_as_one(tmp_path, monkeypatch):
    import base64

    from fastapi.testclient import TestClient

    import luna.web.app as web
    monkeypatch.setenv("LUNA_UPLOADS_DIR", str(tmp_path / "uploads"))
    web._state.clear()
    client = TestClient(web.app, base_url="http://127.0.0.1")
    data = base64.b64encode(json.dumps(_building()).encode()).decode()
    r = client.post("/api/uploads", json={"filename": "tower.json", "content_base64": data})
    assert r.status_code == 200, r.text
    body = r.json()
    b = body["building"]
    assert b["id"] == "U01" and [s["id"] for s in b["storeys"]] == ["B1", "G", "L1"]
    assert body["id"] == "U01-B1"  # the first storey with a clash
    counts = {s["id"]: s["clashes"] for s in b["storeys"]}
    assert counts["B1"] >= 1 and counts["G"] >= 1 and counts["L1"] == 0
    scenes = {s["id"]: s for s in client.get("/api/scenes").json()}
    assert scenes["U01-G"]["building"] == {"id": "U01", "title": b["title"], "storey": "G",
                                           "storey_name": "Ground floor lobby and retail"}
    view = client.get("/api/scenes/U01-G").json()
    assert "R1" in {e["id"] for e in view["elements"]}  # the riser crosses the ground-floor void
    assert any(c.get("storey") == "L1" and c["kind"] in ("service", "structure") for c in view["context"])
    assert client.get("/api/buildings/U01").json()["storeys"][1]["scene_id"] == "U01-G"
    # the next upload gets the next number, not U01 again
    r2 = client.post("/api/uploads", json={"filename": "tower.json", "content_base64": data})
    assert r2.json()["building"]["id"] == "U02"
    assert client.delete("/api/uploads/U01").json() == {"ok": True}
    left = [s["id"] for s in client.get("/api/scenes").json() if s["uploaded"]]
    assert left and all(i.startswith("U02-") for i in left)
    assert client.get("/api/buildings/U01").status_code == 404
