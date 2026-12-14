from pathlib import Path

import pytest

from discovery.citations import validate_citation
from discovery.documents import load_bundle
from discovery.schemas import Citation

BUNDLE = load_bundle(Path(__file__).parent / "fixtures" / "bundle_basic")


def check(doc_id, line, quote):
    return validate_citation(BUNDLE, Citation(doc_id=doc_id, line=line, quote=quote))


def test_valid_citation_passes():
    assert check("01-notes", 5, "runs on Shopify Plus") == (True, "ok")


def test_quote_on_adjacent_line_passes():
    assert check("01-notes", 4, "runs on Shopify Plus")[0] is True


def test_match_ignores_case_and_whitespace():
    assert check("01-notes", 5, "RUNS   on shopify plus")[0] is True


@pytest.mark.parametrize("doc_id,line,quote,reason", [
    ("nope", 1, "anything at all here", "unknown doc"),
    ("01-notes", 0, "runs on Shopify Plus", "line out of range"),
    ("01-notes", 99, "runs on Shopify Plus", "line out of range"),
    ("01-notes", 5, "runs on Magento today", "quote not found"),
    ("01-notes", 5, "Shopify", "empty quote"),
])
def test_invalid_citations(doc_id, line, quote, reason):
    ok, why = check(doc_id, line, quote)
    assert ok is False and reason in why
