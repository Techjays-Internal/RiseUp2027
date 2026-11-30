from pathlib import Path

import pytest

from discovery.documents import BundleError, load_bundle

FIXTURE = Path(__file__).parent / "fixtures" / "bundle_basic"


def _bundle(tmp_path, files: dict[str, bytes]):
    (tmp_path / "docs").mkdir()
    for name, data in files.items():
        (tmp_path / "docs" / name).write_bytes(data)
    return tmp_path


def test_loads_md_and_txt_with_ids():
    b = load_bundle(FIXTURE)
    assert set(b.docs) == {"01-notes", "02-email"}
    assert b.docs["02-email"].doc_type == "email"
    assert b.docs["02-email"].date == "2026-11-20"
    assert b.docs["01-notes"].doc_type == "other"


def test_read_lines_numbers_and_clamps():
    b = load_bundle(FIXTURE)
    out = b.read_lines("01-notes", 0, 999)
    assert out.startswith("1: ")
    assert len(out.splitlines()) == len(b.docs["01-notes"].lines)


def test_read_lines_unknown_doc_raises():
    with pytest.raises(KeyError):
        load_bundle(FIXTURE).read_lines("nope", 1, 2)


def test_line_is_one_indexed():
    d = load_bundle(FIXTURE).docs["01-notes"]
    assert d.line(1).startswith("# Discovery call notes")


def test_empty_bundle_raises(tmp_path):
    (tmp_path / "docs").mkdir()
    with pytest.raises(BundleError, match="no supported documents"):
        load_bundle(tmp_path)


def test_empty_file_skipped_with_warning(tmp_path):
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hello\n", "empty.md": b""}))
    assert "empty" not in b.docs
    assert any("empty.md" in w for w in b.warnings)


def test_non_utf8_replaced_with_warning(tmp_path):
    b = load_bundle(_bundle(tmp_path, {"bad.txt": b"\xff\xfeabc\n"}))
    assert "bad" in b.docs
    assert any("bad.txt" in w for w in b.warnings)


def test_unsupported_extension_ignored_with_warning(tmp_path):
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "deck.pdf": b"%PDF"}))
    assert "deck" not in b.docs
    assert any("deck.pdf" in w for w in b.warnings)


# --- Word (.docx) ----------------------------------------------------------------------

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx(body_xml: str, extra: dict[str, bytes] | None = None) -> bytes:
    """A minimal .docx: a zip holding word/document.xml."""
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {W}><w:body>{body_xml}</w:body></w:document>')
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return buf.getvalue()


def p(*runs: str) -> str:
    return "<w:p>" + "".join(f"<w:r><w:t xml:space=\"preserve\">{r}</w:t></w:r>" for r in runs) + "</w:p>"


def test_docx_paragraphs_become_numbered_lines(tmp_path):
    body = p("Requirements") + p("Launch by ", "March 2027.") + "<w:p/>" + p("Budget: TBD")
    b = load_bundle(_bundle(tmp_path, {"03-rfp.docx": make_docx(body)}))
    d = b.docs["03-rfp"]
    assert d.lines == ["Requirements", "Launch by March 2027.", "", "Budget: TBD"]
    assert b.read_lines("03-rfp", 2, 2) == "2: Launch by March 2027."


def test_docx_tables_become_one_line_per_row(tmp_path):
    def cell(t):
        return f"<w:tc>{p(t)}</w:tc>"
    table = ("<w:tbl><w:tr>" + cell("Item") + cell("Owner") + "</w:tr><w:tr>" + cell("SSO") + cell("IT")
             + "</w:tr></w:tbl>")
    b = load_bundle(_bundle(tmp_path, {"t.docx": make_docx(p("Before") + table + p("After"))}))
    assert b.docs["t"].lines == ["Before", "Item | Owner", "SSO | IT", "After"]


def test_docx_tabs_breaks_and_tracked_changes(tmp_path):
    body = ("<w:p><w:r><w:t>A</w:t><w:tab/><w:t>B</w:t><w:br/><w:t>C</w:t></w:r></w:p>"
            "<w:p><w:ins><w:r><w:t>kept insert</w:t></w:r></w:ins>"
            "<w:del><w:r><w:delText>deleted text</w:delText></w:r></w:del></w:p>")
    b = load_bundle(_bundle(tmp_path, {"x.docx": make_docx(body)}))
    assert b.docs["x"].lines == ["A\tB", "C", "kept insert"]


@pytest.mark.parametrize("data,why", [
    (b"not a zip at all", "not a valid Word file"),
    (make_docx("").replace(b"word/document.xml", b"word/other00000.xml"), "not a valid Word file"),
])
def test_bad_docx_skipped_with_warning(tmp_path, data, why):
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "bad.docx": data}))
    assert "bad" not in b.docs
    assert any("bad.docx" in w and why in w for w in b.warnings)


def test_docx_with_doctype_is_refused(tmp_path):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]>'
                                        f'<w:document {W}><w:body>{p("&a;")}</w:body></w:document>')
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "evil.docx": buf.getvalue()}))
    assert "evil" not in b.docs and any("evil.docx" in w for w in b.warnings)


def test_docx_text_too_large_is_refused(tmp_path, monkeypatch):
    import discovery.documents as D
    monkeypatch.setattr(D, "MAX_DOCX_XML_BYTES", 200)
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "big.docx": make_docx(p("x" * 500))}))
    assert "big" not in b.docs and any("big.docx" in w and "too large" in w for w in b.warnings)


def test_empty_docx_skipped(tmp_path):
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "blank.docx": make_docx("<w:p/>")}))
    assert "blank" not in b.docs and any("blank.docx" in w and "empty" in w for w in b.warnings)


def test_old_doc_format_is_unsupported(tmp_path):
    b = load_bundle(_bundle(tmp_path, {"a.md": b"hi\n", "old.doc": b"\xd0\xcf\x11\xe0"}))
    assert "old" not in b.docs and any("old.doc" in w and "unsupported" in w for w in b.warnings)


def test_docx_reads_text_inside_content_controls(tmp_path):
    body = p("Intro") + f"<w:sdt><w:sdtContent>{p('Inside a control')}</w:sdtContent></w:sdt>" + p("End")
    b = load_bundle(_bundle(tmp_path, {"c.docx": make_docx(body)}))
    assert b.docs["c"].lines == ["Intro", "Inside a control", "End"]
