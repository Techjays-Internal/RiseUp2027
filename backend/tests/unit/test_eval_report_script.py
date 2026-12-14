import importlib.util
import json
import pathlib
import types

import pytest

_SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "eval_report.py"
_ROOT = pathlib.Path(__file__).parents[3]


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("eval_report", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _save(folder: pathlib.Path, name: str, **fields: object) -> str:
    saved = {"arm": "A", "change": None, "control": None, "results": []}
    (folder / name).write_text(json.dumps(saved | fields), "utf-8")
    return name


def test_runs_of_the_same_thing_are_one_row(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    files = [_save(tmp_path, "1.json"), _save(tmp_path, "2.json")]

    assert len(script.load({"name": "A", "files": files}, tmp_path)) == 2


@pytest.mark.parametrize(
    "difference",
    [{"arm": "C"}, {"control": "no_search"}, {"change": "x"}, {"model": "m"}],
)
def test_a_row_that_mixes_two_configurations_is_refused(
    script: types.ModuleType,
    tmp_path: pathlib.Path,
    difference: dict[str, str],
):
    files = [_save(tmp_path, "1.json"), _save(tmp_path, "2.json", **difference)]

    with pytest.raises(script.RowRefusedError, match="differ in"):
        script.load({"name": "A", "files": files}, tmp_path)


def test_a_missing_file_is_refused_not_skipped(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    files = [_save(tmp_path, "1.json"), "gone.json"]

    with pytest.raises(script.RowRefusedError, match="gone.json is missing"):
        script.load({"name": "A", "files": files}, tmp_path)


def test_a_cell_says_each_run_and_what_it_is_out_of(script: types.ModuleType):
    assert script.over_runs([5, 5, 6], [17, 17, 17]) == "5, 5, 6 of 17"
    assert script.over_runs([3], [4]) == "3 of 4"


def test_a_run_is_counted_again_from_its_rows(script: types.ModuleType):
    # A real saved run: the counts must be those of its own summary.
    manifest = json.loads(script.MANIFEST.read_text("utf-8"))
    name = manifest["groups"][0]["rows"][0]["files"][0]
    saved = json.loads((_ROOT / name).read_text("utf-8"))

    found = script.facts(saved)

    assert found["cases"] == saved["cases"]
    assert found["passed"] == saved["passed"]
    assert sum(cases for _, cases in found["kinds"].values()) == saved["cases"]
    assert (
        sum(passed for passed, _ in found["kinds"].values())
        == (saved["passed"])
    )


def test_every_file_the_manifest_names_is_there_and_no_row_is_mixed(
    script: types.ModuleType,
):
    manifest = json.loads(script.MANIFEST.read_text("utf-8"))
    for group in manifest["groups"]:
        for row in group["rows"]:
            assert script.load(row)
