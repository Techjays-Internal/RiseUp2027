"""The eval checker and the golden set's expected values (no model calls)."""

import json
from pathlib import Path

import pytest

from evals.run_evals import check, extract_answer

GOLDEN = [json.loads(line) for line in (Path(__file__).parent.parent / "evals" / "golden.jsonl").read_text().splitlines()
          if line.strip()]


def test_extract_answer_takes_the_last_answer_line():
    assert extract_answer("ANSWER: 1\nthinking...\nANSWER: **42**") == "42"


def test_number_check_allows_rounding_but_not_a_wrong_value():
    case = {"kind": "number"}
    assert check(case, "759,435.00", 759435.0)[0]
    assert not check(case, "759435.10", 759435.0)[0]


def test_text_check_ignores_case_and_trailing_dot():
    assert check({"kind": "text"}, "retail.", "Retail")[0]


def test_refused_and_unknown():
    assert check({"kind": "refused"}, "REFUSED", None)[0]
    assert not check({"kind": "unknown"}, "0", None)[0]


@pytest.mark.parametrize("case", [c for c in GOLDEN if c["expected_sql"]], ids=lambda c: c["id"])
def test_every_expected_sql_runs_and_returns_a_value(workspace, case):
    value = workspace.oracle().execute(case["expected_sql"]).fetchone()[0]
    assert value is not None
