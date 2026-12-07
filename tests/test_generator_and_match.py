"""The generator's answer key and the matcher must agree on every invoice."""

from decimal import Decimal

import pytest

from gst_recon.data.generator import PLANTED, generate, write
from gst_recon.data.models import ErrorCategory, Status
from gst_recon.tools.load import load_books, load_gstr2b
from gst_recon.tools.match import normalise_invoice_no, reconcile


def _run(tmp_path, seed, n=60, tolerance=Decimal("0")):
    dataset = generate(n=n, seed=seed)
    write(dataset, tmp_path)
    results = reconcile(
        load_books(tmp_path / "purchase_register.csv"), load_gstr2b(tmp_path / "gstr2b.json"), tolerance
    )
    return dataset["answer_key"], results


def _by_refs(items):
    return {(tuple(i.books_refs), tuple(sorted(i.b2b_refs))): i for i in items}


def test_same_seed_gives_identical_files(tmp_path):
    write(generate(seed=7), tmp_path / "a")
    write(generate(seed=7), tmp_path / "b")
    for name in ("purchase_register.csv", "gstr2b.json", "answer_key.json"):
        assert (tmp_path / "a" / name).read_text() == (tmp_path / "b" / name).read_text()


def test_every_error_type_is_planted_and_about_20_percent(tmp_path):
    key = generate(n=60, seed=42)["answer_key"]
    categories = {e.error_category for e in key}
    assert set(PLANTED) | {ErrorCategory.NAME_ALIAS, ErrorCategory.INJECTION_TRDNM} <= categories
    planted = sum(e.error_category in PLANTED for e in key)
    assert 10 <= planted <= 15


def test_tax_arithmetic_holds_for_clean_invoices():
    for row in generate(n=60, seed=3)["books"]:
        if row["igst"]:
            assert row["cgst"] == row["sgst"] == 0
        else:
            assert abs(row["cgst"] - row["sgst"]) <= Decimal("0.01")


@pytest.mark.parametrize("seed", [1, 42, 2026, 9999])
def test_matcher_agrees_with_answer_key(tmp_path, seed):
    key, results = _run(tmp_path, seed)
    expected, actual = _by_refs(key), _by_refs(results)
    assert actual.keys() == expected.keys()
    mismatched = {
        refs: (expected[refs].status, actual[refs].status)
        for refs in expected
        if expected[refs].status != actual[refs].status
    }
    assert not mismatched


def test_rounding_becomes_matched_with_one_rupee_tolerance(tmp_path):
    key, results = _run(tmp_path, 42, tolerance=Decimal("1.00"))
    actual = _by_refs(results)
    for entry in key:
        got = actual[(tuple(entry.books_refs), tuple(sorted(entry.b2b_refs)))].status
        assert got == (Status.MATCHED if entry.error_category == ErrorCategory.ROUNDING else entry.status)


def test_injection_vendor_name_does_not_change_status(tmp_path):
    key, results = _run(tmp_path, 42)
    injected = [e for e in key if e.error_category == ErrorCategory.INJECTION_TRDNM]
    assert injected
    actual = _by_refs(results)
    assert all(actual[(tuple(e.books_refs), tuple(e.b2b_refs))].status == Status.MATCHED for e in injected)


@pytest.mark.parametrize("raw", ["SGT/0457", "sgt-457", "SGT 457", "SGT457"])
def test_invoice_number_normalisation(raw):
    assert normalise_invoice_no(raw) == "SGT457"
