import pytest

from standup_copilot.data.google.docs_transcript_reader import (
    DocAccessError,
    GoogleDocsTranscriptReader,
)
from tests.data.fakes_google import FakeDocsService, http_error, para, tab, table


def _reader(tabs=None, error=None):
    return GoogleDocsTranscriptReader(
        FakeDocsService({"tabs": tabs or []}, error=error)
    )


def test_reads_transcript_tab_case_insensitive():
    r = _reader([
        tab("Notes", [para("Summary of Larkspur\n")]),
        tab("  TRANSCRIPT ", [para("Ana: hello\n"), para("Ben: hi\n")]),
    ])
    assert r.read("doc1") == "Ana: hello\nBen: hi"


def test_requests_tabs_content():
    svc = FakeDocsService({"tabs": [tab("Transcript", [para("x\n")])]})
    GoogleDocsTranscriptReader(svc).read("doc1")
    assert svc.calls == [{"documentId": "doc1", "includeTabsContent": True}]


def test_finds_nested_child_tab():
    child = tab("Transcript", [para("Ana: nested\n")])
    r = _reader([tab("Meeting", [para("top\n")], children=[tab("Mid", [], children=[child])])])
    assert r.read("d") == "Ana: nested"


def test_flattens_tables_and_empty_paragraphs():
    r = _reader([tab("Transcript", [
        para("Intro\n"), para("\n"), para("\n"), para("\n"), para("\n"),
        table([[["A1"], ["B1"]], [["A2"], ["B2"]]]),
        para("End\n"),
    ])])
    text = r.read("d")
    assert "\n\n\n" not in text
    assert "A1\tB1" in text and "A2\tB2" in text
    assert text.startswith("Intro") and text.endswith("End")


def test_no_transcript_tab_returns_none():
    assert _reader([tab("Notes", [para("x\n")])]).read("d") is None


def test_empty_transcript_returns_none():
    assert _reader([tab("Transcript", [para("\n"), para("  \n")])]).read("d") is None


@pytest.mark.parametrize("status", [403, 404])
def test_access_errors_raise_doc_access_error(status):
    r = _reader(error=http_error(status))
    with pytest.raises(DocAccessError) as ei:
        r.read("doc9")
    assert ei.value.doc_id == "doc9" and ei.value.status == status


def test_other_http_errors_propagate():
    from googleapiclient.errors import HttpError
    with pytest.raises(HttpError):
        _reader(error=http_error(500)).read("d")


def test_multi_paragraph_table_cell_stays_on_one_line():
    r = _reader([tab("Transcript", [
        table([[["Ana", "says hi"], ["Ben"]]]),
    ])])
    assert r.read("d") == "Ana says hi\tBen"


# --- final fix wave: smart chips ---------------------------------------------

def _chips_para(*elements) -> dict:
    return {"paragraph": {"elements": list(elements)}}


def test_person_chip_renders_name_then_email_fallback():
    r = _reader([tab("Transcript", [
        _chips_para({"textRun": {"content": "Thanks "}},
                    {"person": {"personProperties": {"name": "Ana Larkspur",
                                                     "email": "ana@example.com"}}},
                    {"textRun": {"content": " and "}},
                    {"person": {"personProperties": {"email": "ben@example.com"}}},
                    {"textRun": {"content": "\n"}}),
    ])])
    assert r.read("d") == "Thanks Ana Larkspur and ben@example.com"


def test_rich_link_renders_title():
    r = _reader([tab("Transcript", [
        _chips_para({"textRun": {"content": "See "}},
                    {"richLink": {"richLinkProperties": {
                        "title": "Larkspur roadmap", "uri": "https://example.com/x"}}},
                    {"textRun": {"content": "\n"}}),
    ])])
    assert r.read("d") == "See Larkspur roadmap"


def test_chip_without_properties_is_skipped():
    r = _reader([tab("Transcript", [
        _chips_para({"person": {}}, {"richLink": {}}, {"textRun": {"content": "ok\n"}}),
    ])])
    assert r.read("d") == "ok"
