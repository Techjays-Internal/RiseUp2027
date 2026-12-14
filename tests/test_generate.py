import json
from pathlib import Path

import pytest
import yaml

from discovery.documents import load_bundle
from discovery.llm import ChatResult, FakeLLM
from evals.generate import GenerationError, check_case, make_bundle

EVALS = Path(__file__).resolve().parent.parent / "evals"


def reply(quote_line_text="We run 120 stores across Ohio and Indiana.", quote="120 stores across Ohio"):
    notes = "\n".join(["# Notes: Kroger call", "Date: 2026-11-01", "", f"- {quote_line_text}", "- Budget unclear."])
    return ChatResult(content=json.dumps({
        "documents": [
            {"filename": "01-notes.md", "type": "meeting_notes", "date": "2026-11-01", "author": "Techjays", "text": notes},
            {"filename": "02-email.txt", "type": "email", "date": "2026-11-05", "author": "Client",
             "text": "Hi,\nActually we run 150 stores now.\nThanks"}],
        "facts": [{"text": "They run 120 stores", "doc": "01-notes", "quote": quote}],
        "gaps": ["Budget is unknown"],
        "contradictions": [{"text": "Store count differs", "docs": ["01-notes", "02-email"]}],
        "doc_requests": ["Store list"],
    }))


def test_line_numbers_computed_from_quote(tmp_path):
    case = make_bundle("Kroger", "notes + email contradiction", 7, FakeLLM([reply()]), tmp_path)
    key = yaml.safe_load((case / "answer_key.yaml").read_text(encoding="utf-8"))
    assert key["facts"][0]["line"] == 4 and key["facts"][0]["doc_id"] == "01-notes"
    assert key["company"] == "Kroger" and key["seed"] == 7 and key["source"] == "generated"
    assert key["contradictions"][0]["doc_ids"] == ["01-notes", "02-email"]
    bundle = load_bundle(case)
    assert set(bundle.docs) == {"01-notes", "02-email"} and bundle.docs["02-email"].doc_type == "email"
    assert check_case(case) == []


def test_missing_quote_regenerates_then_raises(tmp_path):
    bad = lambda: reply(quote="a quote that is nowhere")
    llm = FakeLLM([bad(), bad(), bad()])
    with pytest.raises(GenerationError, match="quote"):
        make_bundle("Kroger", "s", 1, llm, tmp_path)
    assert len(llm.calls) == 3  # first try + 2 regenerations
    assert "not found" in llm.calls[1]["messages"][-1]["content"]


def test_bad_then_good_succeeds(tmp_path):
    llm = FakeLLM([ChatResult(content="not json"), reply()])
    case = make_bundle("Kroger", "s", 2, llm, tmp_path)
    assert (case / "answer_key.yaml").exists() and len(llm.calls) == 2


def test_check_case_reports_wrong_line(tmp_path):
    case = make_bundle("Kroger", "s", 3, FakeLLM([reply()]), tmp_path)
    key = yaml.safe_load((case / "answer_key.yaml").read_text(encoding="utf-8"))
    key["facts"][0]["line"] = 2
    (case / "answer_key.yaml").write_text(yaml.safe_dump(key), encoding="utf-8")
    assert any("F1" in p for p in check_case(case))


@pytest.mark.parametrize("case", sorted(p.parent for p in EVALS.glob("*/*/answer_key.yaml")), ids=lambda p: p.name)
def test_every_answer_key_matches_its_documents(case):
    assert check_case(case) == []
