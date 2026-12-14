"""Cost estimates at list price, and the cost and size trace fields."""

from __future__ import annotations

import datetime as dt
import json

import httpx
import pytest

from agent import graph, pricing, raw_loop
from agent.llm import ModelTurn, SubApiModel
from agent.trace import Tracer
from tests.test_subapi import FakeGateway

IN_VAR, OUT_VAR = "AGENT_PRICE_INPUT_PER_MTOK", "AGENT_PRICE_OUTPUT_PER_MTOK"


@pytest.fixture(autouse=True)
def no_price_overrides(monkeypatch):
    """Use the list prices, whatever the shell has set."""
    monkeypatch.delenv(IN_VAR, raising=False)
    monkeypatch.delenv(OUT_VAR, raising=False)


def test_list_prices_give_the_design_examples():
    usd, basis = pricing.estimate("subapi/claude-sonnet-5-5", 47_105, 5_586)
    assert round(usd, 3) == 0.150 and basis == pricing.LIST_BASIS
    assert pricing.estimate("claude-opus-5-5", 1_000_000, 1_000_000)[0] == 24.0


def test_unknown_model_or_alias_gets_no_estimate_and_scripted_costs_nothing():
    assert pricing.estimate("subapi/claude/sonnet", 900, 40) == (
        None,
        "no price for claude/sonnet; no estimate",
    )
    assert pricing.estimate("scripted", 0, 0) == (0.0, "scripted stand-in, no tokens")


def test_env_overrides_both_prices(monkeypatch):
    monkeypatch.setenv(IN_VAR, "1")
    monkeypatch.setenv(OUT_VAR, "2.5")
    for model in ("claude-opus-5-5", "subapi/claude-sonnet-5-5"):
        assert pricing.estimate(model, 1_000_000, 1_000_000) == (3.5, pricing.ENV_BASIS)


@pytest.mark.parametrize("bad", ["four", "-1", "nan"])
def test_unusable_override_is_logged_and_ignored(monkeypatch, caplog, bad):
    monkeypatch.setenv(IN_VAR, bad)
    assert pricing.estimate("claude-opus-5-5", 1_000_000, 0) == (4.0, pricing.LIST_BASIS)
    assert IN_VAR in caplog.text


def _gateway_run(engine):
    """Trace events of a three-call subAPI run via the fake gateway."""
    events = []
    model = SubApiModel(model="claude-opus-5-5", transport=httpx.MockTransport(FakeGateway()))
    question = "What will the weather be in Chennai on 2026-11-20?"
    engine.run(question, dt.date(2026, 11, 18), model, runs_dir=None, on_event=events.append)
    return events


def test_gateway_run_traces_cost_and_sizes_alike_on_both_engines():
    traces = [_gateway_run(engine) for engine in (raw_loop, graph)]
    calls = [[e for e in t if e["event"] == "model_call"] for t in traces]
    # 900 tokens in at $4/M plus 40 out at $20/M, three times.
    assert [c["est_cost_usd"] for c in calls[0]] == [0.0044] * 3
    assert [c["cum_est_cost_usd"] for c in calls[0]] == [0.0044, 0.0088, 0.0132]
    assert {(c["cost_basis"], c["cost_usd"]) for c in calls[0]} == {(pricing.LIST_BASIS, 0.0)}
    sizes = [[c["context_chars"] for c in engine_calls] for engine_calls in calls]
    assert sizes[0] == sizes[1] == sorted(set(sizes[0]))
    tools = [e for e in traces[0] if e["event"] == "tool_call"]
    assert len(tools) == 3 and {t["kind"] for t in tools} == {"ok"}
    assert [t["result_chars"] for t in tools] == [len(json.dumps(t["result"])) for t in tools]
    tracer = Tracer("raw", "fake", dt.date(2026, 11, 18), runs_dir=None)
    tracer.tool_call("get_forecast", {}, {"error": "no data"}, True, 1.0)
    tracer.tool_call("get_forecast", {}, {"error": "none", "kind": "no_data"}, True, 1.0)
    assert [e["kind"] for e in tracer.events[-2:]] == ["error", "no_data"]
    for end in (t[-1] for t in traces):
        totals = [end["totals"][k] for k in ("est_cost_usd", "cost_basis", "max_context_chars")]
        assert totals == [0.0132, pricing.LIST_BASIS, sizes[0][-1]]
        assert " est=$0.013 (list price x gateway tokens) billed=$0.0000 " in Tracer._line(end)


def test_one_unpriced_call_leaves_the_run_without_an_estimate():
    tracer = Tracer("raw", "subapi/claude/sonnet", dt.date(2026, 11, 18), runs_dir=None)
    for model in ("subapi/claude/sonnet", "subapi/claude-opus-5-5"):
        tracer.model_call(1, ModelTurn([], [], "end_turn", model, 900, 40), 2_000)
    assert tracer.events[-1]["est_cost_usd"] == 0.0044
    assert tracer.events[-1]["cum_est_cost_usd"] is None
    tracer.finish({"status": "ok"}, [], ended_by="answer")
    assert tracer.events[-1]["totals"]["est_cost_usd"] is None
    assert " est=n/a (no price for claude/sonnet; no estimate) " in Tracer._line(tracer.events[-1])
