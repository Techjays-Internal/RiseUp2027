"""Cost breakdown: synthetic traces, no API key needed."""
import json

from evals.cost_report import breakdown, latest_full_runs, render


def _trace(root, name, calls):
    p = root / "traces"
    p.mkdir(exist_ok=True)
    (p / f"{name}.jsonl").write_text("\n".join(json.dumps({"type": "model_call", **c}) for c in calls))
    return f"traces/{name}.jsonl"


def _call(i, o):
    return {"input_tokens": i, "output_tokens": o, "cost_usd": i * 0.10 / 1e6 + o * 0.50 / 1e6}


def test_breakdown_splits_cost_by_token_kind_and_call_position(tmp_path):
    t = _trace(tmp_path, "a", [_call(1000, 100), _call(2000, 100), _call(4000, 400)])
    b = breakdown({"results": [{"case": "a", "trace": t}]}, tmp_path)
    assert b["cases"] == 1 and b["avg_calls"] == 3
    assert abs(sum(b["by_position"].values()) - 1) < 1e-9 and b["by_position"]["last call (report)"] > b["by_position"]["first call"]
    assert 0.65 < b["input_share"] < 0.75 and b["price_drift_usd"] < 1e-9


def test_a_missing_trace_is_counted_not_fatal(tmp_path):
    b = breakdown({"results": [{"case": "x", "trace": "traces/gone.jsonl"}, {"case": "y"}]}, tmp_path)
    assert b["cases"] == 0 and b["missing_traces"] == 2


def test_latest_full_runs_ignores_fake_subsets_and_corrupt_files(tmp_path):
    rows = [{"case": str(i)} for i in range(25)]
    (tmp_path / "1.json").write_text(json.dumps({"engine": "raw", "model": "m", "results": rows}))
    (tmp_path / "2.json").write_text(json.dumps({"engine": "raw", "model": "fake", "results": rows}))
    (tmp_path / "3.json").write_text(json.dumps({"engine": "raw", "model": "m", "results": rows[:2]}))
    (tmp_path / "4.json").write_text("{nope")
    assert list(latest_full_runs(tmp_path)) == ["raw"] and latest_full_runs(tmp_path)["raw"]["file"] == "1.json"


def test_render_is_markdown_and_handles_no_runs(tmp_path):
    assert "No full real-model run" in render({}, tmp_path)
    t = _trace(tmp_path, "a", [_call(1000, 100)])
    md = render({"raw": {"model": "m", "file": "f.json", "results": [{"case": "a", "trace": t}]}}, tmp_path)
    assert md.startswith("**raw**") and "| Average cost per case |" in md
