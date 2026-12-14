"""`python -m cia traces` summarises saved runs from files only (no tokens)."""

import json

from cia import config
from cia.__main__ import main
from cia.observe import summarise


def _trace(path, agent, events, wall=10.0, errors=0):
    path.write_text(json.dumps({"agent": agent, "summary": {"wall_time_s": wall, "errors": errors},
                                "events": events}), encoding="utf-8")


def test_summary_averages_cost_latency_errors_and_guards(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path)
    monkeypatch.setattr(config, "PRICE_IN_PER_MTOK", 2.0)
    monkeypatch.setattr(config, "PRICE_OUT_PER_MTOK", 10.0)
    llm = {"type": "llm", "node": "judge", "tokens_in": 1000, "tokens_out": 100, "error": None}  # $0.003
    _trace(tmp_path / "1-graph.json", "graph", [llm, llm], wall=10)
    _trace(tmp_path / "2-graph.json", "graph",
           [llm, {"type": "llm", "node": "judge", "tokens_in": 0, "tokens_out": 0, "error": "500"},
            {"type": "guard", "node": "budget", "error": "run budget reached"},
            {"type": "guard", "node": "screen_code", "output": ["food-app/x.js line 2: ..."], "error": None},
            {"type": "guard", "node": "screen", "output": [], "error": None}], wall=30, errors=1)
    (tmp_path / "3-broken.json").write_text("{not json", encoding="utf-8")  # skipped, not fatal
    s = summarise()["graph"]
    assert s["runs"] == 2 and s["avg_model_calls"] == 2.0
    assert s["avg_cost_usd"] == 0.0045 and s["avg_seconds"] == 20.0 and s["p95_seconds"] == 30
    assert s["runs_with_errors"] == 1 and s["model_errors"] == 1
    assert s["guards_fired"] == {"budget": 1, "screen_code": 1}, "an empty screen is not counted"


def test_traces_command_with_no_traces_explains_what_to_do(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path / "none")
    assert main(["traces"]) == 1
    assert "python -m cia run" in capsys.readouterr().out


def test_traces_command_prints_table(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(config, "TRACES_DIR", tmp_path)
    _trace(tmp_path / "1-raw.json", "raw", [{"type": "llm", "node": "x", "tokens_in": 10,
                                             "tokens_out": 1, "error": None}])
    assert main(["traces", "--last", "5"]) == 0
    out = capsys.readouterr().out
    assert "raw" in out and "cost/run" in out and "API-equivalent" in out
