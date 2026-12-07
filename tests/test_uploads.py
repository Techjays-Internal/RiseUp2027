"""Model upload: CSV and JSON importers and the upload / samples API."""
import base64
import importlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from luna.importers import ImportFailed, import_file

web = importlib.import_module("luna.web.app")

CSV = """# title: Tiny office
# void: 2700-3600
# clearance_rule: electrical|hvac=50
id,name,system,kind,axis,min_x,min_y,min_z,max_x,max_y,max_z,can_resize,movable,opening_max_mm,opening_zone_start,opening_zone_end
B1,Steel beam GL-B,structure,beam,x,0,4800,3143,9000,5000,3600,,,300,2000,7000
D1,Supply air duct 600x400,hvac,duct,,4200,0,3100,4800,9000,3500,yes,,,,
"""


def test_csv_import_reads_meta_rows_and_infers_axis():
    imp = import_file("tiny.csv", CSV.encode())
    s = imp.scene
    assert imp.source == "csv" and s["title"] == "Tiny office"
    assert s["void"] == {"bottom": 2700, "top": 3600} and s["clearance_rules"] == {"electrical|hvac": 50}
    d1 = next(e for e in s["elements"] if e["id"] == "D1")
    assert d1["axis"] == "y" and d1["can_resize"] is True
    b1 = next(e for e in s["elements"] if e["id"] == "B1")
    assert b1["openings"] == {"max_size_mm": 300, "zone": [2000, 7000]}


def test_csv_without_void_infers_it_and_warns():
    text = "\n".join(line for line in CSV.splitlines() if not line.startswith("# void"))
    imp = import_file("tiny.csv", text.encode())
    assert imp.scene["void"] == {"bottom": 3100, "top": 3600}
    assert any("No ceiling void" in w for w in imp.warnings)


@pytest.mark.parametrize("bad, message", [
    (CSV.replace("4200,0,3100,4800,9000,3500", "4200,0,3500,4800,9000,3100"), "max_z must be greater"),
    (CSV.replace(",hvac,duct,", ",hvac,blob,"), "kind must be one of"),
    (CSV.replace("4200,0,3100", "4200,zero,3100"), "min_y must be a number"),
    (CSV.replace("min_z,", ""), "Missing column"),
    (CSV.replace("B1,Steel", "D1,Steel"), "used twice"),
])
def test_bad_csv_says_what_to_fix(bad, message):
    with pytest.raises(ImportFailed, match=message):
        import_file("bad.csv", bad.encode())


def test_unsupported_type_and_too_big_are_refused():
    with pytest.raises(ImportFailed, match="Unsupported file type"):
        import_file("model.dwg", b"x")
    with pytest.raises(ImportFailed, match="can be up to 5 MB"):
        import_file("big.csv", b"x" * 5_000_001)


def test_json_import_of_a_test_scene():
    imp = import_file("S09.json", Path("scenes/S09.json").read_bytes())
    assert imp.source == "json" and len(imp.scene["elements"]) == 8 and imp.scene["id"] == "UPLOAD"


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("LUNA_UPLOADS_DIR", str(tmp_path / "uploads"))
    web._state.clear()
    return TestClient(web.app, base_url="http://127.0.0.1")


def _upload(client, name, text):
    return client.post("/api/uploads", json={"filename": name, "content_base64": base64.b64encode(text.encode()).decode()})


def test_upload_finds_clashes_and_the_scene_works_everywhere(client):
    r = _upload(client, "tiny.csv", CSV)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["id"] == "U01" and body["clashes"] == 1 and body["elements"] == 2 and body["source"] == "csv"
    listed = client.get("/api/scenes").json()
    assert listed[0]["id"] == "U01" and listed[0]["uploaded"] is True and listed[0]["filename"] == "tiny.csv"
    assert any(s["id"] == "S01" and s["uploaded"] is False for s in listed)
    scene = client.get("/api/scenes/U01").json()
    assert [c["id"] for c in scene["clashes"]] == ["C1"]
    fix = [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -400}]
    assert client.post("/api/scenes/U01/preview", json={"clash_id": "C1", "edits": fix}).json()["verify"]["ok"] is True
    assert client.post("/api/scenes/U01/apply", json={"clash_id": "C1", "edits": fix}).json()["clashes"] == []
    assert _upload(client, "second.csv", CSV).json()["id"] == "U02"
    assert client.delete("/api/uploads/U01").json() == {"ok": True}
    assert client.get("/api/scenes/U01").status_code == 404
    assert client.delete("/api/uploads/S01").status_code == 404  # test scenes can't be deleted


def test_bad_upload_is_400_with_the_reason(client):
    r = _upload(client, "bad.csv", CSV.replace(",hvac,duct,", ",hvac,blob,"))
    assert r.status_code == 400 and "kind must be one of" in r.json()["detail"]
    r = client.post("/api/uploads", json={"filename": "x.csv", "content_base64": "not base64!!"})
    assert r.status_code == 400


def test_samples_list_download_and_open(client):
    listed = client.get("/api/samples").json()
    assert isinstance(listed, list)
    for s in listed:
        assert client.get(f"/api/samples/{s['name']}").status_code == 200
    assert client.get("/api/samples/..%2Fpyproject.toml").status_code == 404
    assert client.get("/api/samples/nope.csv").status_code == 404
    if listed:
        opened = client.post(f"/api/samples/{listed[0]['name']}/open")
        assert opened.status_code == 200, opened.text
        assert opened.json()["id"].split("-")[0] == "U01"  # a building opens on one of its storeys, U01-B1
    for s in listed:  # every sample can be viewed without storing it
        r = client.get(f"/api/samples/{s['name']}/scene")
        assert r.status_code == 200 and r.json()["elements"], s["name"]
