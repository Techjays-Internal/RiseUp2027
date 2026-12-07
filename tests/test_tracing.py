"""JSONL tracer: events, totals, cost estimate, file format."""

import json

from support_agent.observability.tracing import MAX_TEXT, Timer, Tracer


def test_model_and_tool_calls_are_totalled(tracer):
    tracer.model_call(model="m", latency_ms=100, input_tokens=1_000_000, output_tokens=100_000, text="", tool_calls=[])
    tracer.tool_call(name="get_order", args={}, result={"ok": True}, ok=True, latency_ms=3)
    s = tracer.summary()
    assert s["model_calls"] == 1 and s["tool_calls"] == 1
    assert s["total_tokens"] == 1_100_000
    assert s["est_cost_usd"] == 3.0 + 1.5  # $3 per M in, $15 per M out


def test_trace_file_is_valid_jsonl(tracer):
    tracer.log("user_message", text="hi")
    tracer.end()
    lines = [json.loads(line) for line in tracer.path.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in lines] == ["run_start", "user_message", "run_end"]
    assert [e["seq"] for e in lines] == [1, 2, 3]
    assert all(e["run_id"] == tracer.run_id and "ts" in e for e in lines)


def test_long_text_is_clipped(tracer):
    rec = tracer.log("agent_reply", text="x" * (MAX_TEXT + 50))
    assert len(rec["text"]) < MAX_TEXT + 40 and rec["text"].endswith("more chars]")


def test_run_end_records_status(tracer):
    tracer.end(status="max_steps")
    assert tracer.events[-1]["event"] == "run_end" and tracer.events[-1]["status"] == "max_steps"


def test_custom_run_id_and_meta(settings):
    t = Tracer(settings.trace_dir, "eval", "m", price_in=0, price_out=0, run_id="W1-01", meta={"case": "W1-01"})
    assert t.path.name == "W1-01.jsonl" and t.events[0]["case"] == "W1-01"


def test_timer_measures_ms():
    with Timer() as t:
        sum(range(1000))
    assert t.ms >= 0
