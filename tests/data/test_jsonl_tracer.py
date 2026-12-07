import json

from standup_copilot.data.repositories.jsonl_tracer import JsonlTracer


def _lines(tracer):
    from pathlib import Path
    return [json.loads(l) for l in Path(tracer.location).read_text().splitlines()]


def test_jsonl_lines_numbered(tmp_path):
    t = JsonlTracer("openai", tmp_path)
    t.log("model", "gpt", {"a": 1}, {"b": 2}, tokens_in=3, tokens_out=4, latency_ms=5)
    t.log("tool", "search_tracker", {}, {"items": []})
    lines = _lines(t)
    assert [l["step"] for l in lines] == [1, 2]
    assert set(lines[0]) == {
        "step", "kind", "name", "input", "output",
        "tokens_in", "tokens_out", "latency_ms", "cost_usd", "error",
    }
    assert t.location.endswith("-openai.jsonl")


def test_summary_ignores_none(tmp_path):
    t = JsonlTracer("x", tmp_path)
    t.log("model", "m", 1, 2, tokens_in=10, tokens_out=5, latency_ms=100)
    t.log("model", "m", 1, 2)
    t.log("tool", "t", 1, 2, latency_ms=7)
    assert t.summary() == {
        "steps": 3, "model_calls": 2, "tool_calls": 1,
        "tokens_in": 10, "tokens_out": 5, "latency_ms": 107, "cost_usd": 0.0,
    }


def test_model_calls_are_costed_at_list_price(tmp_path):
    from standup_copilot.domain.entities.pricing import Pricing
    t = JsonlTracer("x", tmp_path, pricing=Pricing(in_per_mtok=3.0, out_per_mtok=15.0))
    t.log("model", "m", 1, 2, tokens_in=100_000, tokens_out=2_000)  # 0.30 + 0.03
    t.log("tool", "t", 1, 2, tokens_in=999)  # tools are never costed
    t.log("model", "m", 1, 2)  # no usage reported: costs nothing
    lines = _lines(t)
    assert [l["cost_usd"] for l in lines] == [0.33, None, 0.0]
    assert t.summary()["cost_usd"] == 0.33


def test_non_json_values_use_str(tmp_path):
    from datetime import date
    t = JsonlTracer("x", tmp_path)
    t.log("tool", "t", {"d": date(2026, 12, 1)}, None)
    assert _lines(t)[0]["input"] == {"d": "2026-12-01"}


def test_same_second_runs_do_not_overwrite(tmp_path, monkeypatch):
    import standup_copilot.data.repositories.jsonl_tracer as mod
    from datetime import datetime

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 1, 9, 0, 0)

    monkeypatch.setattr(mod, "datetime", Frozen)
    a, b, c = (JsonlTracer("e", tmp_path) for _ in range(3))
    a.log("tool", "t", 1, 2)
    b.log("tool", "t", 1, 2)
    c.log("tool", "t", 1, 2)
    names = sorted(p.name for p in tmp_path.iterdir())
    assert names == [
        "20261201-090000-e-2.jsonl", "20261201-090000-e-3.jsonl", "20261201-090000-e.jsonl",
    ]
