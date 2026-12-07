"""RunBudget: one place for every per-run cap, with a clean stop and the same deterministic verdict."""
from __future__ import annotations

import dataclasses
import json
import shutil
import types

import pytest

from verdictiq.adapters.facts_json import list_cases
from verdictiq.config import get_settings
from verdictiq.graph import run_case
from verdictiq.harness import budget as budget_mod
from verdictiq.harness.budget import BudgetExceeded, RunBudget
from verdictiq.llm import LLMBudgetExceeded, MockLLM
from verdictiq.models import Verdict
from verdictiq.rules.engine import load_pack_by_id
from verdictiq.trace import Tracer

PACK = load_pack_by_id("freight_ratecard")
CASES = {c.name: c for c in list_cases("freight_ratecard")}


def _run(case_dir, llm):
    tracer = Tracer(write=False)
    return run_case(case_dir, PACK, llm, tracer), tracer


def _stops(tracer):
    return [e for e in tracer.events if e.kind == "budget_stop"]


def test_budget_exceeded_is_old_exception():
    assert issubclass(BudgetExceeded, LLMBudgetExceeded)


def test_check_llm_cost_estimate_and_first_stop():
    b = RunBudget(max_cost_usd=0.10)
    b.check_llm()  # first call: estimate $0.01
    b.record_llm(0.09)
    with pytest.raises(BudgetExceeded) as exc:
        b.check_llm()  # 0.09 + 0.09 (mean) > 0.10
    assert exc.value.cap == "cost" and b.stopped == "cost"
    with pytest.raises(BudgetExceeded) as again:
        b.check_step()  # once stopped, everything stays stopped, under the first cap
    assert again.value.cap == "cost" and not again.value.first


def test_llm_calls_and_run_steps_caps():
    b = RunBudget(max_llm_calls=1, max_run_steps=1)
    b.check_llm()
    b.record_llm(0.0)
    b.check_step()
    b.record_step()
    with pytest.raises(BudgetExceeded) as exc:
        b.check_llm()
    assert exc.value.cap == "llm_calls" and exc.value.value == 1 and exc.value.limit == 1
    assert b.usage()["llm_calls"] == 1 and b.usage()["run_steps"] == 1 and b.usage()["stopped"] == "llm_calls"


def test_from_settings_reads_caps():
    s = dataclasses.replace(get_settings("mock"), max_steps=2, max_run_steps=5, max_llm_calls=7,
                            max_cost_usd=0.5, max_run_seconds=30.0)
    b = RunBudget.from_settings(s)
    assert (b.max_steps, b.max_run_steps, b.max_llm_calls, b.max_cost_usd, b.max_run_seconds) == (2, 5, 7, 0.5, 30.0)


def test_cost_cap_stops_cleanly():
    llm = MockLLM(get_settings("mock"), tokens=(20000, 2000))  # $0.09 per call at 3/15 per MTok
    state, tracer = _run(CASES["case_04"], llm)
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(623.04, abs=0.01)
    stops = _stops(tracer)
    assert len(stops) == 1 and stops[0].meta["cap"] == "cost" and stops[0].meta["limit"] == 0.10
    assert state["explanation_source"] == "template"
    assert tracer.llm_calls == 1  # the second call was refused before it was sent
    end = next(e for e in tracer.events if e.kind == "run_end")
    assert end.meta["budget"]["stopped"] == "cost"


def test_wall_time_cap(monkeypatch):
    ticks = iter(range(0, 100_000, 200))
    monkeypatch.setattr(budget_mod, "time", types.SimpleNamespace(perf_counter=lambda: float(next(ticks))))
    state, tracer = _run(CASES["case_04"], MockLLM(get_settings("mock")))
    stops = _stops(tracer)
    assert len(stops) == 1 and stops[0].meta["cap"] == "wall_time"
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(623.04, abs=0.01)
    assert state["explanation_source"] == "template"


def test_wall_time_cap_on_amendment_case_never_wrong_pass(monkeypatch):
    """A stop on an explained case still runs the fallback, so the explained verdict is reached by code."""
    ticks = iter(range(0, 100_000, 200))
    monkeypatch.setattr(budget_mod, "time", types.SimpleNamespace(perf_counter=lambda: float(next(ticks))))
    state, tracer = _run(CASES["case_12"], MockLLM(get_settings("mock")))
    assert _stops(tracer)
    assert state["verdict"] == Verdict.PASS_EXPLAINED


def _two_line_case(tmp_path):
    src = CASES["case_04"]
    case = tmp_path / "two_over"
    shutil.copytree(src, case)
    inv = json.loads((case / "invoice.json").read_text(encoding="utf-8"))
    line = next(ln for ln in inv["lines"] if ln["line_id"] == "L2")
    inv["lines"] = [{**line, "line_id": "L1"}, {**line, "line_id": "L2"}]  # L1 overcharged too
    inv["total"] = round(sum(ln["amount"] for ln in inv["lines"]) + inv["tax"], 2)
    (case / "invoice.json").write_text(json.dumps(inv), encoding="utf-8")
    return case


def test_run_steps_cap_multi_line(tmp_path):
    case = _two_line_case(tmp_path)
    llm = MockLLM(dataclasses.replace(get_settings("mock"), max_run_steps=1))
    state, tracer = _run(case, llm)
    full, _ = _run(case, MockLLM(get_settings("mock")))
    assert full["overcharge"] == pytest.approx(2 * 623.04, abs=0.05)
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(full["overcharge"], abs=0.01)  # both lines still counted
    stops = _stops(tracer)
    assert len(stops) == 1 and stops[0].meta["cap"] == "run_steps" and stops[0].meta["limit"] == 1
    # After the stop the second line runs the fallback only: exactly one investigate LLM call in the run.
    assert sum(1 for e in tracer.events if e.kind == "llm_call" and e.name == "investigate") == 1


def test_max_steps_per_investigation_from_settings():
    llm = MockLLM(dataclasses.replace(get_settings("mock"), max_steps=1))
    state, tracer = _run(CASES["case_04"], llm)
    assert sum(1 for e in tracer.events if e.kind == "llm_call" and e.name == "investigate") == 1
    assert state["verdict"] == Verdict.MISMATCH
    assert not _stops(tracer)  # the per-investigation cap is a normal ending, not a run stop


def test_retries_stop_at_wall_time_cap(monkeypatch):
    """Backoff sleeps count against max_run_seconds: no retry or sleep may run past the cap."""
    from verdictiq.llm import LLMTransient

    now = [0.0]
    monkeypatch.setattr(budget_mod, "time", types.SimpleNamespace(perf_counter=lambda: now[0]))
    monkeypatch.setattr("verdictiq.llm.time.sleep", lambda s: now.__setitem__(0, now[0] + s))
    monkeypatch.setattr("verdictiq.llm.random.uniform", lambda a, b: 1.0)  # backoff 1 s, then 2 s
    attempts = []

    class Flaky(MockLLM):
        def _chat(self, messages, *, model, json_mode, context):
            attempts.append(now[0])
            raise LLMTransient("boom", "http_5xx")

    llm = Flaky(dataclasses.replace(get_settings("mock"), max_run_seconds=1.5))
    state, tracer = _run(CASES["case_04"], llm)
    stops = _stops(tracer)
    assert len(stops) == 1 and stops[0].meta["cap"] == "wall_time"
    assert len(attempts) == 2 and now[0] == 1.0  # one retry after a 1 s sleep; the 2 s wait would not fit
    assert state["verdict"] == Verdict.MISMATCH
    assert state["overcharge"] == pytest.approx(623.04, abs=0.01)
