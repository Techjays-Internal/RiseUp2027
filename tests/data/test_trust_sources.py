import json

from standup_copilot.data.repositories.file_eval_history import FileEvalHistory
from standup_copilot.data.repositories.jsonl_run_log import JsonlRunLog


def test_eval_history_reads_suites_and_skips_broken(tmp_path):
    (tmp_path / "holdout").mkdir()
    (tmp_path / "research").mkdir()
    base = {"engine": "raw", "model": "m", "started_at": "2026-12-01T18:41:04",
            "passed": 2, "failed": 1}
    (tmp_path / "a.json").write_text(json.dumps(base))
    (tmp_path / "holdout" / "b.json").write_text(json.dumps({**base, "engine": "langgraph"}))
    (tmp_path / "research" / "c.json").write_text(json.dumps({**base, "engine": "research"}))
    (tmp_path / "broken.json").write_text("{not json")
    (tmp_path / "missing.json").write_text(json.dumps({"engine": "raw"}))
    runs = FileEvalHistory(tmp_path).list_runs()
    assert sorted((r.suite, r.engine) for r in runs) == [
        ("extraction", "raw"), ("holdout", "langgraph"), ("research", "research")]
    assert runs[0].total == 3 and runs[0].errored == 0
    assert FileEvalHistory(tmp_path / "nope").list_runs() == []


def test_run_log_parses_traces(tmp_path):
    events = [
        {"kind": "model", "tokens_in": 100, "tokens_out": 10, "latency_ms": 500},
        {"kind": "tool", "name": "search_meetings"},
        {"kind": "submit", "output": ["bad"], "error": "quote not found on line 2"},
        {"kind": "submit", "output": "ok", "error": None},
    ]
    (tmp_path / "20261205-175147-brief.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n{torn")
    (tmp_path / "20261205-175147-raw-2.jsonl").write_text(
        json.dumps({"kind": "error", "name": "model", "error": "504"}))
    (tmp_path / "notes.jsonl").write_text("ignored")
    runs = {r.agent: r for r in JsonlRunLog(tmp_path).list_runs()}
    assert set(runs) == {"brief", "raw"}
    brief = runs["brief"]
    assert (brief.model_calls, brief.tool_calls, brief.tokens_in, brief.latency_ms) == (1, 1, 100, 500)
    assert brief.accepted and brief.rejections == ("quote not found on line 2",)
    assert brief.started_at.hour == 17
    assert runs["raw"].errors == 1 and not runs["raw"].accepted
