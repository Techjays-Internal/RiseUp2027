import importlib.util
import json
import pathlib
import types

import pytest

_SCRIPT = pathlib.Path(__file__).parents[2] / "scripts" / "run_evals.py"
STEP = {"arm": "A", "change": None, "repetition": 1}


@pytest.fixture(scope="module")
def script() -> types.ModuleType:
    spec = importlib.util.spec_from_file_location("run_evals", _SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_step_is_on_record_before_it_ends(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    record = tmp_path / "run.json"

    script.open_held_out_step("run-1", STEP, record)

    saved = json.loads(record.read_text("utf-8"))
    assert saved["run_id"] == "run-1"
    assert saved["steps"][0]["arm"] == "A"
    assert "started_at" in saved["steps"][0]
    assert "finished_at" not in saved["steps"][0]

    script.end_held_out_step("evals/results/x.json", 0, record)

    step = json.loads(record.read_text("utf-8"))["steps"][0]
    assert step["results"] == "evals/results/x.json"
    assert step["crashed_runs"] == 0
    assert "finished_at" in step


def test_the_same_step_is_never_started_twice(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    record = tmp_path / "run.json"
    script.open_held_out_step("run-1", STEP, record)

    # Even when the first try died before it ended.
    with pytest.raises(script.HeldOutRefusedError, match="started before"):
        script.open_held_out_step("run-1", STEP, record)

    assert len(json.loads(record.read_text("utf-8"))["steps"]) == 1


def test_another_step_of_the_same_run_is_allowed(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    record = tmp_path / "run.json"
    script.open_held_out_step("run-1", STEP, record)

    script.open_held_out_step("run-1", STEP | {"repetition": 2}, record)
    script.open_held_out_step("run-1", STEP | {"arm": "C"}, record)
    script.open_held_out_step("run-1", STEP | {"change": "x"}, record)

    assert len(json.loads(record.read_text("utf-8"))["steps"]) == 4


def test_a_second_run_is_refused(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    record = tmp_path / "run.json"
    script.open_held_out_step("run-1", STEP, record)

    with pytest.raises(script.HeldOutRefusedError, match="run once"):
        script.open_held_out_step("run-2", STEP | {"arm": "C"}, record)


def test_a_closed_run_takes_no_more_steps(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    record = tmp_path / "run.json"
    script.open_held_out_step("run-1", STEP, record)
    script.close_held_out("run-1", record)

    with pytest.raises(script.HeldOutRefusedError, match="closed"):
        script.open_held_out_step("run-1", STEP | {"arm": "C"}, record)
    with pytest.raises(script.HeldOutRefusedError):
        script.close_held_out("run-2", record)


def test_closing_a_run_that_never_started_is_refused(
    script: types.ModuleType, tmp_path: pathlib.Path
):
    with pytest.raises(script.HeldOutRefusedError, match="no held-out run"):
        script.close_held_out("run-1", tmp_path / "run.json")
