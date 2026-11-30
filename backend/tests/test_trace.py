import json

from medbuddy import trace


def test_tracer_writes_one_json_line_per_event(tmp_path, monkeypatch):
    monkeypatch.setattr(trace, "TRACES_DIR", tmp_path)
    tracer = trace.Tracer(run_id="r1")
    tracer.log("run_start", message="hi")
    tracer.log("model_call", input_tokens=100, output_tokens=20, latency_ms=5, tool_calls=[])
    tracer.log("tool_call", tool="find_medicine", args={"name": "x"}, result={}, latency_ms=1)
    tracer.log("model_call", input_tokens=50, output_tokens=10, latency_ms=5, tool_calls=[])
    summary = tracer.close(stop_reason="answered")

    lines = [json.loads(l) for l in tracer.path.read_text().splitlines()]
    assert [l["kind"] for l in lines] == ["run_start", "model_call", "tool_call", "model_call", "run_end"]
    assert [l["step"] for l in lines] == [1, 2, 3, 4, 5]
    assert summary["model_calls"] == 2 and summary["tool_calls"] == 1
    assert (summary["input_tokens"], summary["output_tokens"]) == (150, 30)
    assert lines[-1]["stop_reason"] == "answered"
    assert tracer.tools_called() == ["find_medicine"]


def test_cost_uses_configured_prices(tmp_path, monkeypatch):
    monkeypatch.setattr(trace, "TRACES_DIR", tmp_path)
    monkeypatch.setattr(trace, "PRICE_IN_PER_1M", 3.0)
    monkeypatch.setattr(trace, "PRICE_OUT_PER_1M", 15.0)
    tracer = trace.Tracer()
    tracer.log("model_call", input_tokens=1_000_000, output_tokens=100_000)
    assert tracer.summary()["cost_usd"] == 4.5
