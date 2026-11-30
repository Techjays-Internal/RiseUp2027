"""Run trace: every model call and rule-engine call is recorded with latency and tokens."""

import json

from scheme_agent.cli import _turn
from scheme_agent.graph import ProfileUpdate, build_graph, initial_state
from scheme_agent.state import Rule, Scheme
from scheme_agent.trace import Tracer

from .stubs import StubLLM


def _scheme(id, *rules):
    return Scheme(id=id, name=id, ministry="m", category="health", summary="s", benefit="b",
                  eligibility=list(rules), required_documents=[], apply_url="https://x", source_url="https://x")


def test_trace_records_model_and_tool_steps(tmp_path):
    llm = StubLLM(update=ProfileUpdate(age=70), text="answer", seen=[])
    schemes = [_scheme("a", Rule(field="age", op="gte", value=60))]
    tracer = Tracer()
    state = _turn(build_graph(llm, schemes), initial_state(), "I am 70", tracer)
    assert state["done"] and state["tracer"] is None

    kinds = [s["kind"] for s in tracer.steps]
    assert "tool" in kinds and "model" in kinds
    tool = next(s for s in tracer.steps if s["kind"] == "tool")
    assert tool["tool"] == "match_all" and tool["eligible"] == 1 and tool["known_fields"] == 1
    model = next(s for s in tracer.steps if s["kind"] == "model")
    assert model["node"] == "answer" and model["latency_ms"] >= 0

    path = tracer.write(tmp_path)
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert rows[-1]["kind"] == "total" and rows[-1]["model_calls"] == 1
    assert "total:" in tracer.summary()


def test_graph_runs_without_tracer():
    llm = StubLLM(update=ProfileUpdate(age=70), text="answer", seen=[])
    state = _turn(build_graph(llm, [_scheme("a", Rule(field="age", op="gte", value=60))]), initial_state(), "hi")
    assert state["done"]
