"""PDF import: the element schedule table in a PDF becomes a scene (a drawing alone has no heights)."""
from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import pdfplumber
import pytest
from fpdf import FPDF

from luna.importers import ImportFailed, import_file
from luna.importers.pdf import MAX_PAGES, NO_TABLE, parse_pdf
from luna.importers.table import COLUMNS
from luna.scene import scene_from_dict

ROOT = Path(__file__).resolve().parents[1]


def _script():
    spec = importlib.util.spec_from_file_location("make_sample_pdf", ROOT / "scripts" / "make_sample_pdf.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


make = _script()


def _elements(scene: dict) -> dict[str, dict]:
    """Elements as the scene model sees them (after its own defaults), keyed by id."""
    return {e.id: e.to_dict() for e in scene_from_dict({"id": "X", **scene}).elements.values()}


def _assert_same_scene(original: dict, imported: dict) -> None:
    assert _elements(imported) == _elements(original)
    a, b = scene_from_dict(original), scene_from_dict({"id": "X", **imported})
    assert (b.void_bottom, b.void_top) == (a.void_bottom, a.void_top)
    assert b.default_clearance_mm == a.default_clearance_mm
    assert b.clearance_rules == a.clearance_rules
    assert b.description == a.description


def _big_scene(n: int = 60) -> dict:
    """n elements in a loose grid, one with a long name that wraps inside its cell, and a long description."""
    kinds = [("structure", "beam"), ("hvac", "duct"), ("plumbing", "pipe"), ("drainage", "gravity_pipe"),
             ("fire", "sprinkler_main"), ("electrical", "tray")]
    elements = []
    for i in range(n):
        system, kind = kinds[i % len(kinds)]
        x0, y0 = (i % 10) * 1500, (i // 10) * 1500
        along_x = i % 2 == 0
        size = (1200, 200) if along_x else (200, 1200)
        z0 = 2800 + (i % 5) * 120
        e = {"id": f"E{i + 1:02d}", "name": f"{system.title()} {kind.replace('_', ' ')} run {i + 1}",
             "system": system, "kind": kind, "axis": "x" if along_x else "y",
             "box": {"min": [x0, y0, z0], "max": [x0 + size[0], y0 + size[1], z0 + 100]},
             "can_resize": kind in {"duct", "tray"} and i % 4 == 1}
        if kind == "beam":
            e["openings"] = {"max_size_mm": 200 + i, "zone": [x0 + 100, x0 + 900]}
        elements.append(e)
    elements[7]["name"] = ("Drainage gravity pipe from the level 5 plant room to the riser in core B, "
                           "laid to fall at 1 in 80, cast iron")
    return {"id": "BIG", "title": "Sixty elements", "description": " ".join(["A long description that wraps."] * 12),
            "void": {"bottom": 2700, "top": 3600}, "default_clearance_mm": 30,
            "clearance_rules": {"electrical|hvac": 50, "electrical|plumbing": 100}, "elements": elements}


def test_schedule_header_is_exactly_the_csv_columns():
    assert make.COLUMNS == COLUMNS


@pytest.mark.parametrize("scene_id", ["S08", "S13"])
def test_round_trip_scene_to_pdf_to_scene(tmp_path, scene_id):
    original = json.loads((ROOT / "scenes" / f"{scene_id}.json").read_text())
    path = tmp_path / "sample.pdf"
    path.write_bytes(make.build_pdf(original, "Round trip"))
    imp = parse_pdf(path.read_bytes(), path.name)
    assert imp.source == "pdf"
    assert imp.scene["title"] == "Round trip"
    _assert_same_scene(original, imp.scene)
    # and through the full upload path (dispatch + common checks)
    full = import_file(path.name, path.read_bytes())
    assert full.warnings == []
    _assert_same_scene(original, full.scene)


@pytest.mark.parametrize("repeat_header", [False, True])
def test_schedule_continues_across_pages(tmp_path, repeat_header):
    original = _big_scene(60)
    data = make.build_pdf(original, "Sixty elements", repeat_header=repeat_header)
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        assert len(pdf.pages) >= 3  # drawing + at least two schedule pages
        first_row = pdf.pages[2].extract_tables()[0][0]
        assert (first_row[0] == "id") is repeat_header  # without repeats, page 3 starts mid-table
    imp = parse_pdf(data, "big.pdf")
    assert [e["id"] for e in imp.scene["elements"]] == [e["id"] for e in original["elements"]]
    _assert_same_scene(original, imp.scene)


def test_meta_lines_are_case_insensitive_and_accept_hash_style():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    for line in ["# TITLE: Hand-made schedule", "description: Two elements.", "VOID: 2600 - 3500",
                 "# clearance: 40", "Clearance Rule: electrical|hvac=60"]:
        pdf.cell(0, 6, line, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(4)
    with pdf.table(borders_layout="ALL", text_align="LEFT") as table:
        for r in [["ID", "Name", "System", "Kind", "Min X", "Min Y", "Min Z", "Max X", "Max Y", "Max Z"],
                  ["B1", "Beam", "structure", "beam", "0", "0", "3100", "6000", "200", "3500"],
                  ["T1", "Tray", "electrical", "tray", "1000", "-500", "3000", "1300", "4000", "3100"]]:
            row = table.row()
            for v in r:
                row.cell(v)
    imp = parse_pdf(bytes(pdf.output()), "hand.pdf")
    s = imp.scene
    assert s["title"] == "Hand-made schedule"
    assert s["description"] == "Two elements."
    assert s["void"] == {"bottom": 2600, "top": 3500}
    assert s["default_clearance_mm"] == 40
    assert s["clearance_rules"] == {"electrical|hvac": 60}
    assert [e["id"] for e in s["elements"]] == ["B1", "T1"]
    assert s["elements"][1]["axis"] == "y"  # blank axis: the longer horizontal side


def test_drawing_without_schedule_is_refused():
    pdf = FPDF(orientation="L")
    pdf.add_page()
    pdf.rect(20, 20, 150, 8)
    pdf.rect(60, 10, 10, 120)
    pdf.set_font("Helvetica", size=10)
    pdf.text(20, 150, "Level 3 ceiling void, plan")
    with pytest.raises(ImportFailed) as err:
        parse_pdf(bytes(pdf.output()), "drawing.pdf")
    assert str(err.value) == NO_TABLE
    assert "a drawing alone has no heights" in str(err.value)


def test_a_table_that_is_not_a_schedule_is_refused():
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    with pdf.table(borders_layout="ALL") as table:
        for r in [["Drawing", "Revision"], ["M-301", "C"]]:
            row = table.row()
            for v in r:
                row.cell(v)
    with pytest.raises(ImportFailed, match="No element schedule table found"):
        parse_pdf(bytes(pdf.output()), "titleblock.pdf")


def test_not_a_pdf_is_refused():
    with pytest.raises(ImportFailed, match="not a PDF"):
        parse_pdf(b"id,name,system\nB1,Beam,structure\n", "fake.pdf")


def test_damaged_pdf_is_refused():
    with pytest.raises(ImportFailed, match="could not be read"):
        parse_pdf(b"%PDF-1.7\n" + b"\x00garbage" * 50, "broken.pdf")


def test_password_protected_pdf_is_refused():
    pdf = FPDF()
    pdf.set_encryption(owner_password="owner", user_password="secret")
    pdf.add_page()
    pdf.set_font("Helvetica", size=9)
    pdf.cell(0, 6, "Title: locked")
    with pytest.raises(ImportFailed, match="password"):
        parse_pdf(bytes(pdf.output()), "locked.pdf")


def test_too_many_pages_is_refused():
    pdf = FPDF()
    pdf.set_font("Helvetica", size=9)
    for i in range(MAX_PAGES + 1):
        pdf.add_page()
        pdf.cell(0, 6, f"page {i + 1}")
    with pytest.raises(ImportFailed, match=f"{MAX_PAGES + 1} pages"):
        parse_pdf(bytes(pdf.output()), "long.pdf")


@pytest.mark.parametrize("name", ["office-void-drawing.pdf", "plant-corridor-schedule.pdf"])
def test_samples_import_with_three_to_eight_clashes(name):
    from luna.geometry import detect

    path = ROOT / "samples" / name
    if not path.exists():
        pytest.skip(f"samples/{name} not generated")
    imp = import_file(name, path.read_bytes())
    assert 3 <= len(detect(scene_from_dict(imp.scene))) <= 8
