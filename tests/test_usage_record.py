"""Each model call of a run becomes one LlmCall row, both engines; DB trouble never breaks it."""

import datetime as dt
from unittest import mock

import pytest
from django.db import DatabaseError

from agent import graph, pricing, raw_loop, usage
from agent.llm import ScriptedModel
from agent.store import FileStore
from tests import test_usage  # sets up Django and gives the in-memory LlmCall table
from weather import persist, usage_models
from weather.models import LlmCall
from weather.usage_models import save_calls

db, DB = test_usage.db, test_usage.DB
AS_OF = dt.date(2026, 11, 18)
QUESTION = "Weather in Chennai on 2026-11-20?"
_broken_save = mock.Mock(side_effect=DatabaseError("database down"))


class _Priced(ScriptedModel):
    """The scripted steps, reported as a priced model with made-up token counts."""

    def respond(self, system, messages, tools):
        """The scripted turn, with tokens that differ per call."""
        mt = super().respond(system, messages, tools)
        mt.model, mt.input_tokens, mt.output_tokens = "claude-sonnet-5-5", 900 + len(messages), 40
        return mt


def _run(engine):
    """One scripted run with no trace file; return the result and its model_call events."""
    events = []
    result = engine.run(
        QUESTION, AS_OF, _Priced(), FileStore(), runs_dir=None, on_event=events.append
    )
    return result, [e for e in events if e["event"] == "model_call"]


@pytest.mark.parametrize("engine", [raw_loop, graph], ids=["raw", "graph"])
def test_every_model_call_becomes_one_row(engine, db):
    result, calls = _run(engine)
    assert len(calls) == result.totals["model_calls"] >= 2
    result.llm_calls[0]["response"] += "Bearer fake-tok-1 " + "x" * 20_000  # redact, cap
    assert save_calls(result.llm_calls, using=DB) == len(calls)
    rows = list(db.order_by("created_at", "pk"))
    assert "fake-tok-1" not in rows[0].response and rows[0].truncated  # via LlmCall.save
    assert {(r.source, r.run_id) for r in rows} == {("weather-agent", result.run_id)}
    for row, e in zip(rows, calls, strict=True):
        assert row.model == "claude-sonnet-5-5"
        assert (row.input_tokens, row.output_tokens) == (e["input_tokens"], e["output_tokens"])
        est = pricing.estimate(row.model, row.input_tokens, row.output_tokens)
        assert (row.est_cost_usd, row.cost_basis) == est == (e["est_cost_usd"], e["cost_basis"])
        assert (row.latency_ms, row.stop_reason) == (e["latency_ms"], e["stop_reason"])
        assert '"system"' in row.prompt and QUESTION in row.prompt
        assert '"get_forecast"' in row.payload and row.response
    assert sum(r.input_tokens for r in rows) == result.totals["input_tokens"]


def test_db_failure_is_logged_and_saves_nothing(db, monkeypatch, caplog):
    result, _ = _run(raw_loop)
    monkeypatch.setattr(LlmCall, "save", _broken_save)
    assert save_calls(result.llm_calls, using=DB) == 0 and not db.exists()
    assert "could not save" in caplog.text


def test_save_run_saves_the_calls_and_survives_their_failure(db, monkeypatch):
    result, calls = _run(graph)
    monkeypatch.setattr(persist.AgentRun.objects, "create", lambda **kw: "run-row")
    saved = []
    monkeypatch.setattr(persist, "save_calls", lambda rows: saved.extend(rows) or len(rows))
    assert persist.save_run(result) == "run-row" and len(saved) == len(calls)
    monkeypatch.setattr(persist, "save_calls", lambda rows: save_calls(rows, using=DB))
    monkeypatch.setattr(LlmCall, "save", _broken_save)
    assert persist.save_run(result) == "run-row"


def test_cli_and_evals_record_only_when_a_db_is_configured(monkeypatch):
    result, calls = _run(raw_loop)
    monkeypatch.setenv("AGENT_STORE", "file")
    assert usage.record_if_configured(result) == 0
    monkeypatch.setenv("AGENT_STORE", "db")
    monkeypatch.setattr(usage_models, "save_calls", _broken_save)
    assert usage.record_if_configured(result) == 0  # logged, not raised
    monkeypatch.setattr(usage_models, "save_calls", len)
    assert usage.record_if_configured(result) == len(calls)
