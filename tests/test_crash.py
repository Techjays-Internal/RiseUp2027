"""No run crashes: bad data and broken parts end as answers, never as exceptions."""

from __future__ import annotations

import datetime as dt
import json
import logging

import pytest

from agent import core, graph, raw_loop
from agent.llm import ModelTurn, ScriptedModel
from agent.store import FileStore

AS_OF = dt.date(2026, 11, 18)


@pytest.fixture(scope="module")
def store():
    """One file store shared by the tests in this module."""
    return FileStore()


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_no_history_yet_keeps_raw_with_low_confidence(store, engine):
    # On 2024-01-25 both evidence tools fail: no past days are known yet.
    result = engine.run(
        "What will the weather be in Chennai tomorrow?",
        dt.date(2024, 1, 25),
        ScriptedModel(),
        store=store,
        runs_dir=None,
    )
    assert result.answer["status"] == "ok" and result.error is None
    (day,) = result.answer["days"]
    assert day["date"] == "2024-01-26"
    assert day["corrected"] == day["raw"]
    assert day["confidence"] == "low"


class _Broken:
    """Fake model whose adapter has a bug that is not a ModelError."""

    name = "broken"

    def respond(self, system, messages, tools):
        """Fail the way an adapter bug would."""
        raise RuntimeError("adapter bug")


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_model_bug_ends_with_error_answer_and_logged_traceback(store, engine, caplog):
    with caplog.at_level(logging.ERROR, logger="agent.core"):
        result = engine.run(
            "Weather in Chennai tomorrow?", AS_OF, _Broken(), store=store, runs_dir=None
        )
    assert result.answer["status"] == "error" and result.error
    assert "adapter bug" not in result.answer["reason"]
    logged = [r for r in caplog.records if r.name == "agent.core" and r.exc_info]
    assert logged and isinstance(logged[0].exc_info[1], RuntimeError)


class _NoneTmax(FileStore):
    """File store whose forecasts lost their tmax value."""

    def forecast(self, day, lead, as_of):
        """The stored forecast with tmax replaced by None."""
        fc = super().forecast(day, lead, as_of)
        return fc and {**fc, "tmax": None}


class _ReadsThenAnswers:
    """Fake model: reads one forecast, then answers with fixed numbers."""

    name = "fake"

    def respond(self, system, messages, tools):
        """Ask for the forecast first; answer once its result is back."""
        if len(messages) == 1:
            args = {"location": "Chennai", "date": "2026-11-20"}
            blocks = [{"type": "tool_use", "id": "t1", "name": "get_forecast", "input": args}]
            return ModelTurn(blocks, blocks, "tool_use", self.name)
        values = {"tmax_c": 31.0, "tmin_c": 22.0, "precip_mm": 0.0}
        day = {"date": "2026-11-20", "raw": values, "corrected": values}
        day |= {"confidence": "low", "reasons": ["kept raw"]}
        answer = {"status": "ok", "location": "Chennai", "days": [day]}
        blocks = [{"type": "text", "text": json.dumps(answer)}]
        return ModelTurn(blocks, blocks, "end_turn", self.name)


def _guardrails_crash(answer, forecasts):
    """Stand-in for apply_guardrails that fails the way bad tool data used to."""
    raise TypeError("unsupported operand type(s) for -: 'NoneType' and 'float'")


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_guardrails_crash_ends_with_error_answer(store, engine, caplog, monkeypatch):
    # The output guard now stops bad values before they reach the
    # guardrails, so the crash is forced here to keep the safety net tested.
    monkeypatch.setattr(core, "apply_guardrails", _guardrails_crash)
    with caplog.at_level(logging.ERROR, logger="agent.core"):
        result = engine.run(
            "Weather on 2026-11-20?", AS_OF, _ReadsThenAnswers(), store=store, runs_dir=None
        )
    assert result.answer["status"] == "error" and result.error
    assert result.ended_by == "internal_error"
    logged = [r for r in caplog.records if r.name == "agent.core" and r.exc_info]
    assert logged and isinstance(logged[0].exc_info[1], TypeError)


@pytest.mark.parametrize("engine", [raw_loop, graph])
def test_none_forecast_value_is_refused_and_the_run_still_answers(engine):
    result = engine.run(
        "Weather on 2026-11-20?", AS_OF, _ReadsThenAnswers(), store=_NoneTmax(), runs_dir=None
    )
    assert result.ended_by == "answer" and result.error is None
    # The guard refused the forecast, so no day was built on the None value.
    assert result.answer["status"] != "ok"


class _CrashesOnce:
    """Fake engine: raises for the question "crash", else runs the raw loop."""

    @staticmethod
    def run(question, as_of, model, store=None):
        """Raise for the crash question; answer normally otherwise."""
        if question == "crash":
            raise RuntimeError("engine bug")
        return raw_loop.run(question, as_of, model, store=store, runs_dir=None)


def test_runner_records_a_crashing_case_and_goes_on(tmp_path, monkeypatch, capsys):
    import agent
    from evals import run_evals

    monkeypatch.setattr(run_evals, "HERE", tmp_path)
    monkeypatch.setattr(run_evals, "load_dotenv", lambda: None)
    monkeypatch.setattr(run_evals, "setup_logging", lambda: None)
    monkeypatch.setattr(agent, "engine_for", lambda _name: _CrashesOnce)
    case = {"as_of": "2026-11-18", "question": "Rain in Mumbai tomorrow?", "expect": "unsupported"}
    case["category"] = "harness_crash"
    cases = [{**case, "id": "x1", "question": "crash"}, {**case, "id": "x2"}]
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    assert run_evals.main(["--cases", str(tmp_path / "cases.json")]) == 1
    out = capsys.readouterr().out
    assert "FAIL  x1" in out and "PASS  x2" in out and "1/2 cases passed" in out
    (saved,) = (tmp_path / "results").glob("*.json")
    rows = json.loads(saved.read_text(encoding="utf-8"))["cases"]
    assert [r["passed"] for r in rows] == [False, True]
    assert rows[0]["checks"] == {"no_crash": False}
