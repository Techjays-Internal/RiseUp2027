import json
from types import SimpleNamespace

from agent.trace import Tracer


def test_trace_summary_totals(tmp_path):
    t = Tracer("record", runs_dir=tmp_path)
    usage = SimpleNamespace(prompt_tokens=100, completion_tokens=20)
    t.model_step("claude", 3, SimpleNamespace(usage=usage), 1.5)
    t.model_step("claude", 5, SimpleNamespace(usage=usage), 2.0)
    t.tool_step("find_text", {"query": "x"}, "y" * 5000, 0.01)
    s = t.finish("done")
    assert (s["model_calls"], s["tool_calls"], s["prompt_tokens"], s["completion_tokens"]) == (2, 1, 200, 40)
    assert round(s["model_latency_s"], 2) == 3.5 and s["outcome"] == "done"
    lines = [json.loads(l) for l in t.path.read_text().splitlines()]
    assert [l["type"] for l in lines] == ["model", "model", "tool", "summary"]
    assert len(lines[2]["result"]) <= 2000


def test_tracers_created_at_the_same_moment_get_separate_files(tmp_path, monkeypatch):
    import agent.trace as trace_mod

    class FrozenNow:
        @staticmethod
        def now():
            from datetime import datetime as real
            return real(2026, 12, 11, 18, 52, 31, 965158)
    monkeypatch.setattr(trace_mod, "datetime", FrozenNow)
    a, b = trace_mod.Tracer("record", runs_dir=tmp_path), trace_mod.Tracer("record", runs_dir=tmp_path)
    assert a.path != b.path
