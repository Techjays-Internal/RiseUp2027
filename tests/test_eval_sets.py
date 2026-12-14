"""The dev set (cases.json) and the held-out set (heldout.json) stay apart and valid."""

import json

import pytest

from evals import run_evals
from evals.summary import CATEGORIES

SETS = ("cases.json", "heldout.json")


def _load(name: str) -> list[dict]:
    return json.loads((run_evals.HERE / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", SETS)
def test_every_case_is_well_formed(name):
    cases = _load(name)
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        assert case.get("category") in CATEGORIES, case["id"]
        assert case["expect"] in ("ok", "unsupported"), case["id"]
        assert ("target" in case) + ("targets" in case) == (case["expect"] == "ok"), case["id"]


def test_sets_do_not_overlap_and_reach_fifty_cases():
    dev, held = _load("cases.json"), _load("heldout.json")
    assert not {c["id"] for c in dev} & {c["id"] for c in held}
    # The same question on the same day in both sets would leak the held-out answer.
    assert not {(c["as_of"], c["question"]) for c in dev} & {
        (c["as_of"], c["question"]) for c in held
    }
    assert len(dev) + len(held) >= 50
    assert len(held) >= 15
