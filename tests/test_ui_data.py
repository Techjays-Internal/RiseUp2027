import json

import pytest

from pepsight.ui.data import case_rows, list_eval_runs, list_traces, step_title


def write(path, data):
    path.write_text(json.dumps(data))


def trace_data(question, outcome="answered"):
    return {
        "question": question,
        "started_at": "2026-12-09T10:00:00+00:00",
        "outcome": outcome,
        "steps": [],
        "totals": {"input_tokens": 1000, "output_tokens": 200, "latency_ms": 2500},
    }


def test_list_traces_newest_first_and_skips_broken_files(tmp_path):
    write(tmp_path / "run-20261201T000000Z.json", trace_data("old"))
    write(tmp_path / "run-20261209T000000Z.json", trace_data("new"))
    (tmp_path / "run-20261205T000000Z.json").write_text("{not json")

    traces = list_traces(tmp_path)

    assert [t.question for t in traces] == ["new", "old"]
    assert traces[0].tokens == 1200
    assert traces[0].seconds == 2.5


def test_trace_label_truncates_long_questions(tmp_path):
    write(tmp_path / "run-1.json", trace_data("x" * 100))

    label = list_traces(tmp_path)[0].label

    assert label.endswith("x" * 67 + "...")
    assert "answered" in label


def test_list_eval_runs_computes_averages(tmp_path):
    cases = [
        {"id": "a", "passed": True, "input_tokens": 900, "output_tokens": 100, "seconds": 10},
        {"id": "b", "passed": False, "input_tokens": 2900, "output_tokens": 100, "seconds": 30},
    ]
    write(
        tmp_path / "eval-20261204T000000Z.json",
        {"run_at": "20261204T000000Z", "passed": 1, "total": 2, "cases": cases},
    )

    run = list_eval_runs(tmp_path)[0]

    assert (run.passed, run.total) == (1, 2)
    assert run.avg_tokens == 2000
    assert run.avg_seconds == 20
    assert run.label == "20261204T000000Z | 1/2 passed"


def test_list_eval_runs_handles_empty_cases(tmp_path):
    write(tmp_path / "eval-1.json", {"run_at": "x", "passed": 0, "total": 0, "cases": []})

    assert list_eval_runs(tmp_path)[0].avg_tokens == 0


def test_case_rows_marks_pass_and_fail():
    run = {
        "cases": [
            {"id": "a", "passed": True, "reason": "ok", "input_tokens": 5, "output_tokens": 5},
            {"id": "b", "passed": False, "reason": "missing [3.0]"},
        ]
    }

    rows = case_rows(run)

    assert [r["result"] for r in rows] == ["PASS", "FAIL"]
    assert rows[0]["tokens"] == 10
    assert rows[1]["reason"] == "missing [3.0]"


def test_step_title_for_model_call_requesting_tools():
    step = {
        "index": 1,
        "kind": "model_call",
        "latency_ms": 9834.5,
        "details": {
            "input_tokens": 2635,
            "output_tokens": 137,
            "tool_calls": [{"name": "get_business_glossary"}, {"name": "list_tables"}],
        },
    }

    assert step_title(step) == (
        "Step 1 - model asks for get_business_glossary, list_tables - 9.8s - "
        "2,635 in / 137 out tokens"
    )


def test_step_title_for_final_answer_and_tool_error():
    answer = {
        "index": 5,
        "kind": "model_call",
        "latency_ms": 1000,
        "details": {"input_tokens": 1, "output_tokens": 2, "tool_calls": []},
    }
    error = {
        "index": 4,
        "kind": "tool_call",
        "latency_ms": 300,
        "details": {"name": "run_query", "is_error": True},
    }

    assert "model writes the answer" in step_title(answer)
    assert step_title(error) == "Step 4 - tool run_query (ERROR) - 0.3s"


def test_eval_run_average_cost_only_when_every_case_has_one(tmp_path):
    priced = [{"id": "a", "passed": True, "cost_usd": 0.1}, {"id": "b", "passed": True, "cost_usd": 0.3}]
    write(tmp_path / "eval-2.json", {"run_at": "2", "passed": 2, "total": 2, "cases": priced})
    write(tmp_path / "eval-1.json", {"run_at": "1", "passed": 1, "total": 1, "cases": [{"id": "a", "passed": True}]})

    new, old = list_eval_runs(tmp_path)

    assert new.avg_cost == pytest.approx(0.2)
    assert old.avg_cost is None


def test_case_rows_show_category_and_cost():
    run = {"cases": [{"id": "a", "passed": False, "failure_category": "looped", "cost_usd": 0.1234}]}

    row = case_rows(run)[0]

    assert row["category"] == "looped"
    assert row["cost"] == "$0.123"


def test_step_title_for_model_error_and_retries():
    error = {"index": 1, "kind": "model_error", "latency_ms": 5000, "details": {"error": "x"}}
    retried = {
        "index": 2,
        "kind": "model_call",
        "latency_ms": 1000,
        "details": {"input_tokens": 1, "output_tokens": 1, "tool_calls": [], "retries": 2},
    }

    assert step_title(error) == "Step 1 - model unreachable after retries - 5.0s"
    assert step_title(retried).endswith("- 2 retries")


def test_step_title_shows_trimmed_results_and_repeats():
    model_step = {
        "index": 3,
        "kind": "model_call",
        "latency_ms": 1000,
        "details": {
            "input_tokens": 10,
            "output_tokens": 2,
            "tool_calls": [],
            "trimmed_results": 2,
        },
    }
    repeat_step = {
        "index": 4,
        "kind": "tool_call",
        "latency_ms": 0,
        "details": {"name": "run_query", "is_error": True, "repeated": True},
    }

    assert step_title(model_step).endswith("2 old results trimmed")
    assert step_title(repeat_step) == "Step 4 - tool run_query (REPEAT, not run)"
