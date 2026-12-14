"""The paired comparison of two results files: its names and its counts."""

import collections
import importlib.util
import pathlib
import types

import pytest

from utility_driven_rag_agent.gathering.domain import aspects
from utility_driven_rag_agent.gathering.domain import grading

_SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "compare_arms.py"


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("compare_arms", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _case() -> grading.Case:
    return grading.Case.model_validate(
        {
            "case_id": "T1",
            "behaviour": "A",
            "trigger_id": "m-90",
            "as_of": "2002-02-01T09:00:00Z",
            "goal": "What must be known first?",
            "critical_ids": ["m-01"],
            "critical_groups": [["m-01"]],
            "superseded_ids": ["m-03"],
            "noise_ids": [],
            "expect_gap": False,
            "expect_conflict": True,
            "expect_no_gathering": False,
            "quotes": {"m-01": "The volume agreed is 35,465 Dth/d."},
            "verified_by": "test",
            "notes": "",
        }
    )


def test_two_arms_are_named_by_their_arm(script: types.ModuleType):
    names = script.side_names([{"arm": "A"}, {"arm": "B"}], ["x", "y"])

    assert names == ["A", "B"]


def test_two_files_of_one_arm_get_two_names(script: types.ModuleType):
    saved = [{"arm": "D"}, {"arm": "D"}]

    names = script.side_names(saved, ["20261218T021117Z", "20261218T024518Z"])
    swapped = script.side_names(saved, ["20261218T024518Z", "20261218T021117Z"])

    assert names == ["D@20261218T021117Z", "D@20261218T024518Z"]
    assert swapped == names[::-1]
    # Even one file given twice has two sides.
    assert script.side_names(saved, ["same", "same"]) == [
        "D@same#1",
        "D@same#2",
    ]


def test_a_win_of_one_side_is_counted_on_that_side(script: types.ModuleType):
    # Seven pairs: six passed on both sides, one on the first only.
    passed = collections.Counter(
        {(True, True): 6, (True, False): 1, (False, False): 10}
    )
    first, second = script.side_names(
        [{"arm": "D"}, {"arm": "D"}], ["early", "late"]
    )

    table = script.two_by_two(passed, first, second)
    swapped = script.two_by_two(
        collections.Counter(
            {(True, True): 6, (False, True): 1, (False, False): 10}
        ),
        second,
        first,
    )

    assert table == {
        "both": 6,
        "only_D@early": 1,
        "only_D@late": 0,
        "neither": 10,
    }
    # The same two files the other way round: the win moves with its file.
    assert swapped["only_D@early"] == 1
    assert swapped["only_D@late"] == 0


def test_two_sides_with_one_name_are_refused(script: types.ModuleType):
    with pytest.raises(ValueError, match="Both sides are named D"):
        script.two_by_two(collections.Counter(), "D", "D")


def test_a_failed_run_stays_in_its_pair_with_nothing_reached(
    script: types.ModuleType,
):
    row = {"case_id": "T1", "crashed": True, "error": "RuntimeError: down"}

    report = script._report(_case(), row, None, {})  # noqa: SLF001

    assert report is not None
    assert [need.reach for need in report.needs] == [
        aspects.Reach.RUN_FAILED,
        aspects.Reach.RUN_FAILED,
    ]
    for need in report.needs:
        side = script._side(need, _case(), None, None)  # noqa: SLF001
        assert (side["reached"], side["used"]) == (False, False)
        assert side["lost_at"] == "control"
        assert "memory" not in side
