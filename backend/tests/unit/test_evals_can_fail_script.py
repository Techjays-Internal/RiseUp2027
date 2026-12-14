import importlib.util
import json
import pathlib
import types

import pytest

from utility_driven_rag_agent.gathering.infrastructure import search_controls

_SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "evals_can_fail.py"
_ROOT = pathlib.Path(__file__).parents[3]
SHOWN = "needed evidence shown to the writer"
USED = "needed evidence used by the brief"


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("evals_can_fail", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _card(shown: int, used: int, sources: int, passed: int):
    return {
        SHOWN: (shown, 8),
        USED: (used, 8),
        "sources": (sources, 12),
        "cases passed": (passed, 12),
    }


@pytest.mark.parametrize(
    "control", ["no_search", "keyword_only", "vector_only"]
)
def test_a_weakened_search_must_show_the_writer_less(
    script: types.ModuleType, control: str
):
    weakened = search_controls.Control(control)
    real = _card(shown=4, used=4, sources=11, passed=5)

    assert script.fell(weakened, real, _card(0, 0, 5, 3))[0]
    # The same evidence shown is not lower, whatever else moved.
    assert not script.fell(weakened, real, _card(4, 0, 0, 0))[0]
    assert not script.fell(weakened, real, _card(5, 4, 11, 5))[0]


def test_a_bare_writer_is_judged_on_the_brief_not_on_what_it_was_shown(
    script: types.ModuleType,
):
    bare = search_controls.Control.BARE_WRITER
    real = _card(shown=4, used=3, sources=9, passed=4)

    assert script.fell(bare, real, _card(4, 3, 7, 4))[0]
    # The same brief scores is not lower: the check must be able to fail.
    assert not script.fell(bare, real, _card(4, 3, 9, 4))[0]
    assert not script.fell(bare, real, _card(0, 3, 9, 4))[0]


def test_the_scorecard_of_a_saved_run_is_its_own_counts(
    script: types.ModuleType,
):
    path = _ROOT / "evals" / "results" / "20261218T080730Z.json"
    saved = json.loads(path.read_text("utf-8"))

    card = script.score(saved["results"])

    assert card["cases passed"] == (saved["passed"], saved["cases"])
    assert card[SHOWN] == (5, 13)
    assert card["context"] == (3, 11)
    # A run with the search off, on the same cases: nothing is shown.
    off = _ROOT / "evals" / "results" / "20261218T091452Z.json"
    weak = script.score(json.loads(off.read_text("utf-8"))["results"])
    assert weak[SHOWN] == (0, 13)
    assert script.fell(search_controls.Control.NO_SEARCH, card, weak)[0]
