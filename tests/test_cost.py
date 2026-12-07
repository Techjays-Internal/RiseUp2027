"""Cost per model call, the per-run cost cap, and cost/latency in the summaries — offline, fakes only."""

import json

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver

from sukhamano import cli, extract, graph, llm, raw_loop, trace

STATE = {"history": [{"day": 4, "dose": "missed", "symptoms": ["dizziness"]}], "alerted": [], "doctor_suggested": False}


def call(name, args, cid="c1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def trace_lines(tmp_path):
    return [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines()]


class FakeProc:
    def __init__(self, out, code=0):
        self.stdout, self.returncode, self.stderr = json.dumps(out), code, ""


@pytest.fixture
def no_sleep(monkeypatch):
    monkeypatch.setattr(llm, "sleep", lambda s: None)


# ---- cost on every llm trace line ------------------------------------------------------

def test_estimate_cost_math_table_and_env_override(monkeypatch):
    assert llm.estimate_cost("claude", 1_000_000, 0) == 2.0  # unknown model name: Sonnet prices
    assert llm.estimate_cost("claude-sonnet-5-5", 1000, 100) == pytest.approx(0.002 + 0.001)
    assert llm.estimate_cost("claude-opus-5-5", 1000, 100) == pytest.approx(0.004 + 0.002)
    assert llm.estimate_cost("haiku", None, None) == 0.0
    monkeypatch.setenv("SUKHAMANO_PRICE_IN_PER_MTOK", "3")
    monkeypatch.setenv("SUKHAMANO_PRICE_OUT_PER_MTOK", "15")
    assert llm.estimate_cost("opus", 1000, 100) == pytest.approx(0.003 + 0.0015)


def test_claude_cli_cost_is_the_commands_own_figure(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc(
        {"is_error": False, "result": "hi", "total_cost_usd": 0.0110489,
         "usage": {"input_tokens": 2, "cache_creation_input_tokens": 2730, "output_tokens": 6}}))
    trace.new_run("test")
    message = llm.chat([{"role": "user", "content": "x"}])
    assert message["calls"] == 1 and message["cost_usd"] == 0.011049
    line = trace_lines(tmp_path)[-1]
    assert line["step"] == "llm" and line["cost_usd"] == 0.011049 and "cost_estimated" not in line
    assert trace.run_cost() == pytest.approx(0.0110489)


def test_claude_cli_without_a_cost_is_estimated(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc(
        {"is_error": False, "result": "hi", "usage": {"input_tokens": 1000, "output_tokens": 100}}))
    llm.chat([{"role": "user", "content": "x"}])
    line = trace_lines(tmp_path)[-1]
    assert line["cost_usd"] == 0.003 and line["cost_estimated"] is True


def test_claude_cli_retries_count_as_calls_and_cost(monkeypatch, tmp_path, no_sleep):
    """The transient retry and the one-time nudge retry are model calls: counted and paid for."""
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    replies = iter([
        FakeProc({"is_error": True, "result": "usage limit reached", "total_cost_usd": 0.001}, code=1),
        FakeProc({"is_error": False, "structured_output": {"tool_calls": [], "answer": "no idea"},
                  "total_cost_usd": 0.01}),  # first reply calls no tool: nudged once
        FakeProc({"is_error": False, "structured_output": {"tool_calls": [{"name": "get_alerts", "arguments": {}}],
                                                           "answer": ""}, "total_cost_usd": 0.02}),
    ])
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: next(replies))
    trace.new_run("test")
    message = llm.chat([{"role": "user", "content": "?"}], tools=[{"type": "function", "function": {"name": "x"}}])
    assert message["calls"] == 3 and message["cost_usd"] == 0.031
    assert [line["cost_usd"] for line in trace_lines(tmp_path) if line["step"] == "llm"] == [0.011, 0.02]
    assert trace.run_cost() == pytest.approx(0.031)


def test_subapi_cost_is_estimated_and_marked(monkeypatch, tmp_path, no_sleep):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setenv("LLM_MODEL", "claude-sonnet")
    ok = httpx.Response(200, json={"choices": [{"message": {"content": "hi"}, "finish_reason": "stop"}],
                                   "usage": {"prompt_tokens": 2000, "completion_tokens": 100}},
                        request=httpx.Request("POST", "http://gw/v1/chat/completions"))
    busy = httpx.Response(429, request=httpx.Request("POST", "http://gw/v1/chat/completions"))
    replies = iter([busy, ok])
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: next(replies))
    trace.new_run("test")
    message = llm.chat([{"role": "user", "content": "x"}])
    assert message["calls"] == 2 and message["cost_usd"] == 0.005  # 2000 x $2/M + 100 x $10/M
    line = trace_lines(tmp_path)[-1]
    assert line["cost_usd"] == 0.005 and line["cost_estimated"] is True
    assert trace.run_cost() == pytest.approx(0.005)


def test_run_cost_resets_per_run_and_needs_a_run():
    trace._cost.set(None)
    trace.add_cost(1.0)  # no run started: nothing to add to
    assert trace.run_cost() == 0.0
    trace.new_run("a")
    trace.add_cost(0.25)
    assert trace.run_cost() == 0.25
    trace.new_run("b")
    assert trace.run_cost() == 0.0


# ---- the per-run cost cap --------------------------------------------------------------

def paid_tools(cost):
    """A fake model that always asks for a tool and charges the run `cost` per call."""
    made = []

    def chat(messages, **_):
        made.append(1)
        trace.add_cost(cost)
        return {"content": "", "tool_calls": [call("get_alerts", {})], "calls": 1, "cost_usd": cost}
    chat.made = made
    return chat


def _graph(monkeypatch, model):
    monkeypatch.setattr(llm, "chat", model)
    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "qa"}}
    agent.update_state(cfg, STATE, as_node="act")
    return agent, cfg


def test_graph_stops_cleanly_at_the_cost_cap(monkeypatch, tmp_path):
    monkeypatch.setenv("SUKHAMANO_RUN_COST_CAP_USD", "0.05")
    model = paid_tools(0.03)
    agent, cfg = _graph(monkeypatch, model)
    trace.new_run("family_question")
    out = agent.invoke({"event": {"kind": "family_question", "text": "?", "day": 5}}, cfg)
    assert len(model.made) == 2  # 0.03, 0.06 >= 0.05: the third call is never made
    assert out["decision"] == "family_answer_stopped" and out["reason"] == "cost_cap after 2 model call(s)"
    assert out["sent"][0]["text"] == "💬 " + graph.QA_STOPPED.format(elder="Amma")
    guard = [line for line in trace_lines(tmp_path) if line.get("rule") == "cost_cap"]
    assert guard == [{**guard[0], "step": "guard", "name": "qa_model", "allowed": False, "cap_usd": 0.05}]


def test_raw_loop_stops_cleanly_at_the_cost_cap(monkeypatch, tmp_path):
    monkeypatch.setenv("SUKHAMANO_RUN_COST_CAP_USD", "0.05")
    model = paid_tools(0.03)
    trace.new_run("raw_loop")
    answer, steps = raw_loop.answer("?", STATE, today=5, chat=model)
    assert (answer, steps) == (raw_loop.STOPPED.format(elder="Amma"), 2) and len(model.made) == 2
    lines = trace_lines(tmp_path)
    assert any(line.get("rule") == "cost_cap" and line["name"] == "raw_step" for line in lines)
    assert lines[-1]["reason"] == "cost_cap after 2 model call(s)"


def test_loops_count_the_backends_retries(monkeypatch):
    """A chat() that made 2 backend calls uses 2 of the turn limit, in both loops."""
    def two_calls_each(messages, **_):
        if messages[-1]["role"] == "tool":
            return {"content": "Missed on Thursday.", "calls": 2}
        return {"content": "", "tool_calls": [call("get_day", {"day": "Thu"})], "calls": 2}

    agent, cfg = _graph(monkeypatch, two_calls_each)
    out = agent.invoke({"event": {"kind": "family_question", "text": "Thu?", "day": 5}}, cfg)
    assert out["decision"] == "family_answer" and out["reason"] == "4 model call(s)"
    assert raw_loop.answer("Thu?", STATE, today=5, chat=two_calls_each) == ("Missed on Thursday.", 4)


def test_symptom_reader_falls_back_to_keywords_over_the_cap(monkeypatch, tmp_path):
    monkeypatch.setenv("SUKHAMANO_READER", "llm")
    monkeypatch.setenv("SUKHAMANO_RUN_COST_CAP_USD", "0.01")
    monkeypatch.setattr(llm, "chat", lambda *a, **k: pytest.fail("no model call over the cap"))
    trace.new_run("text")
    trace.add_cost(0.01)
    facts = extract.extract("text", "dizzy, skipped my tablet")
    assert facts["dose"] == "missed" and facts["symptoms"] == ["dizziness"]
    assert trace_lines(tmp_path)[-1] | {"ts": None, "run": None} == {
        "ts": None, "run": None, "step": "guard", "name": "extract_symptoms", "allowed": False, "rule": "cost_cap",
        "run_cost_usd": 0.01, "cap_usd": 0.01}


def test_under_the_cap_nothing_is_traced(monkeypatch, tmp_path):
    trace.new_run("x")
    assert llm.run_cost_cap() == llm.DEFAULT_RUN_COST_CAP
    assert llm.cost_cap_reached("qa_model") is False
    assert not (tmp_path / "trace.jsonl").exists()


# ---- summaries ------------------------------------------------------------------------

def test_run_stats():
    assert cli.run_stats([]) == {"runs": 0}
    stats = cli.run_stats([(100.0, 0.01, 40.0), (300.0, 0.03, 0.0), (200.0, 0.02, 20.0)])
    assert stats == {"runs": 3, "latency_ms": {"avg": 200.0, "p50": 200.0, "p95": 300.0},
                     "model_ms": {"avg": 20.0, "p50": 20.0, "p95": 40.0},
                     "cost_usd": {"avg": 0.02, "total": 0.06}}


def test_decision_eval_report_has_per_run_latency_and_cost(tmp_path, capsys):
    report = tmp_path / "r.json"
    assert cli.main(["eval", "--report", str(report)]) == 0
    per_run = json.loads(report.read_text())["per_run"]
    assert per_run["runs"] >= 15 and per_run["cost_usd"] == {"avg": 0.0, "total": 0.0}  # keyword reader: free
    assert set(per_run["latency_ms"]) == {"avg", "p50", "p95"}
    assert per_run["model_ms"] == {"avg": 0.0, "p50": 0.0, "p95": 0.0}  # keyword reader: no model time
    assert "per run (n=" in capsys.readouterr().out


@pytest.mark.parametrize("loop", ["graph", "raw"])
def test_qa_eval_report_has_per_run_latency_and_cost(monkeypatch, tmp_path, capsys, loop):
    def model(messages, **_):
        trace.add_cost(0.004)
        if messages[-1]["role"] == "tool":
            return {"content": "I can't say."}
        return {"content": "", "tool_calls": [call("get_alerts", {})]}

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", model)
    report = tmp_path / "qa.json"
    cli.main(["eval", "--set", "qa", "--loop", loop, "--report", str(report)])
    data = json.loads(report.read_text())
    assert data["per_run"]["runs"] == data["total"]
    assert data["per_run"]["cost_usd"]["avg"] == pytest.approx(0.008)  # two calls per question
    assert all(c["cost_usd"] == pytest.approx(0.008) and c["ms"] >= 0 for c in data["cases"])
    assert "cost avg $0.0080" in capsys.readouterr().out


def test_qa_eval_reports_model_time_apart_from_end_to_end(monkeypatch, tmp_path, capsys):
    import time as _time

    def slow_model(messages, **_):
        _time.sleep(0.01)
        if messages[-1]["role"] == "tool":
            return {"content": "I can't say."}
        return {"content": "", "tool_calls": [call("get_alerts", {})]}

    monkeypatch.setattr(llm, "available", lambda: True)
    monkeypatch.setattr(llm, "chat", slow_model)
    report = tmp_path / "qa.json"
    cli.main(["eval", "--set", "qa", "--report", str(report)])
    data = json.loads(report.read_text())
    for c in data["cases"]:
        assert 20 <= c["model_ms"] <= c["ms"]  # two model calls of >= 10 ms each, inside the whole run
    assert data["per_run"]["model_ms"]["avg"] <= data["per_run"]["latency_ms"]["avg"]
    assert llm.chat is slow_model  # the timing wrapper is removed after the eval
    assert "end-to-end avg" in capsys.readouterr().out
