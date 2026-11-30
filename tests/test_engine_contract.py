"""Both engines must pass the same golden cases. This is the guard against being forced to switch:
if the framework engine ever has to be replaced, the hand-written loop (and any new adapter) is held
to the same contract."""
import json
import pathlib
import tempfile
from datetime import datetime

import pytest

from agent.engine import investigate
from agent.schemas import Period
from agent.store import LogStore
from agent.trace import Trace
from evals.fake_model import ScriptedModel, pai_function_model
from evals.graders.code import grade

CASES = pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases" / "dev"


@pytest.mark.parametrize("case", sorted(p.name for p in CASES.iterdir() if p.is_dir()))
@pytest.mark.parametrize("engine", ["pydantic_ai", "raw"])
def test_engine_passes_golden_case(case, engine):
    key = json.loads((CASES / case / "answer.json").read_text())
    store = LogStore.from_parquet(CASES / case / "window.parquet")
    period = Period(start=datetime.fromisoformat(key["period"]["start"]), end=datetime.fromisoformat(key["period"]["end"]))
    kw = {"model": pai_function_model()} if engine == "pydantic_ai" else {"model": "fake", "complete": ScriptedModel()}
    report, run, _ = investigate(period, store, engine=engine, trace=Trace(directory=pathlib.Path(tempfile.mkdtemp())), **kw)
    g = grade(key, report.model_dump(mode="json"), store)
    assert g["passed"], (engine, case, g["failed"])
    assert run.stop_reason == "submitted" and not report.incomplete
