"""Eval runner checks: case fields, and the per-run summary."""

from __future__ import annotations

import json
import re
from types import SimpleNamespace

import pytest

from agent import pricing
from agent.trace import NO_CALLS_BASIS
from evals import run_evals
from evals.run_evals import baseline_table, check_case
from evals.summary import (
    CATEGORIES,
    SCRIPTED_BASIS,
    SCRIPTED_LABEL,
    by_category,
    category_report,
    group_of,
    p95,
    report,
    stats,
    summarize,
)

TOOLS = ["get_forecast", "get_past_errors", "find_similar_days"]
RAW = {"tmax_c": 31.0, "tmin_c": 22.0, "precip_mm": 0.0}
WEEKEND = ["2026-11-21", "2026-11-22"]
LIST = "list price x gateway tokens"


class _Store:
    """Fake store: every day's actual weather equals the raw forecast."""

    def actual(self, day):
        return {"tmax": 31.0, "tmin": 22.0, "precip": 0.0}


def _run(dates, tmax=None, skipped=(), tools=TOOLS):
    """A fake run answering `dates`; `tmax` maps a date to its corrected tmax."""
    days = [
        {"date": d, "raw": RAW, "corrected": RAW | {"tmax_c": (tmax or {}).get(d, 31.0)}}
        for d in dates
    ]
    skipped = [{"date": d, "reason": "too far ahead"} for d in skipped]
    answer = {"status": "ok", "days": days, "skipped": skipped}
    return SimpleNamespace(answer=answer, error=None, tool_sequence=tools, guardrail_notes=[])


def _case(**fields):
    return {"id": "x", "as_of": "2026-11-18", "expect": "ok", **fields}


def _failed(case, run):
    return [name for name, ok in check_case(case, run, _Store())["checks"].items() if not ok]


def test_targets_need_every_listed_day_in_any_order():
    case = _case(targets=WEEKEND)
    assert _failed(case, _run(WEEKEND[::-1])) == []
    assert _failed(case, _run(WEEKEND[:1])) == ["date", "not_worse"]
    assert _failed(case, _run(WEEKEND[1:])) == ["date", "not_worse"]


def test_one_day_over_the_tolerance_fails_and_day_scores_are_kept():
    case = _case(targets=WEEKEND)
    # 1.0 C worse than raw is within TOLERANCE_C; 1.5 C is not.
    assert _failed(case, _run(WEEKEND, tmax={"2026-11-22": 32.0})) == []
    run = _run(WEEKEND, tmax={"2026-11-22": 32.5})
    assert _failed(case, run) == ["not_worse"]
    row = check_case(case, run, _Store())
    assert row["day_scores"]["2026-11-21"]["tmax"]["corr_err"] == 0.0
    assert row["day_scores"]["2026-11-22"]["tmax"]["corr_err"] == 1.5
    assert row["scores"] == {}


def test_any_needs_every_answered_day_one_to_five_days_ahead():
    case = _case(targets="any")
    in_range = ["2026-11-19", "2026-11-23"]
    assert _failed(case, _run(in_range)) == []
    for extra in ("2026-11-24", "2026-11-18"):  # 6 days ahead, and the asking day
        assert _failed(case, _run([*in_range, extra])) == ["date"]
    refused = SimpleNamespace(
        answer={"status": "unsupported", "reason": "r"},
        error=None,
        tool_sequence=[],
        guardrail_notes=[],
    )
    assert _failed(case, refused) == ["date"]


def test_skipped_days_must_be_in_the_answers_skipped_list():
    case = _case(targets=["2026-11-20"], skipped=["2026-11-27"])
    assert _failed(case, _run(["2026-11-20"], skipped=["2026-11-27"])) == []
    assert _failed(case, _run(["2026-11-20"])) == ["skipped"]


def test_max_tool_calls_bounds_the_tool_sequence():
    case = _case(target="2026-11-20", max_tool_calls=3)
    assert _failed(case, _run(["2026-11-20"])) == []
    assert _failed(case, _run(["2026-11-20"], tools=TOOLS * 2)) == ["max_tool_calls"]


def test_single_day_case_is_scored_as_before():
    assert run_evals.TOLERANCE_C == 1.0
    row = check_case(_case(target="2026-11-20"), _run(["2026-11-20"]), _Store())
    assert list(row["checks"]) == ["answered", "tools", "date", "guardrail", "not_worse"]
    assert set(row["scores"]) == {"tmax", "tmin", "precip"} and "day_scores" not in row
    # The aggregate MAE stays over single-day cases, so the baselines
    # leave out the targets cases too.
    assert baseline_table([_case(targets="any"), _case(targets=WEEKEND)], _Store()) == {}


def test_every_golden_ok_case_names_its_days_once():
    cases = json.loads((run_evals.HERE / "cases.json").read_text(encoding="utf-8"))
    assert len({c["id"] for c in cases}) == len(cases)
    for case in cases:
        assert ("target" in case) + ("targets" in case) == (case["expect"] == "ok"), case["id"]


def _row(
    group,
    wall_ms=None,
    passed=True,
    ended_by="answer",
    est=0.0,
    basis=SCRIPTED_BASIS,
    tokens=(0, 0),
):
    """A result row; with no `wall_ms` it is a crashed case's row."""
    row = {"group": group, "passed": passed}
    if wall_ms is None:
        return row
    totals = {
        "wall_ms": wall_ms,
        "input_tokens": tokens[0],
        "output_tokens": tokens[1],
        "est_cost_usd": est,
        "cost_basis": basis,
    }
    return row | {"ended_by": ended_by, "totals": totals}


def test_summary_averages_runs_per_group_and_leaves_crashes_out():
    rows = [
        _row("answered", 100.0, est=0.01, basis=LIST, tokens=(1000, 100)),
        _row("answered", 300.0, est=0.03, basis=LIST, tokens=(3000, 300), passed=False),
        _row("refused", 200.0, ended_by="refusal", est=0.02, basis=LIST, tokens=(2000, 200)),
        _row("answered", passed=False),
    ]
    runs = summarize(rows)
    assert runs["scripted"] is False
    assert runs["all"] == {
        "n": 4,
        "passed": 2,
        "ended_by": {"answer": 2, "refusal": 1, "crashed": 1},
        "wall_ms": {"mean": 200.0, "median": 200.0, "p95": 300.0, "min": 100.0, "max": 300.0},
        "mean_tokens": {"input": 2000.0, "output": 200.0},
        "est_cost_usd": {"mean": 0.02, "total": 0.06},
    }
    assert runs["answered"]["n"] == 3 and runs["answered"]["passed"] == 1
    assert runs["answered"]["ended_by"] == {"answer": 2, "crashed": 1}
    assert runs["answered"]["est_cost_usd"] == {"mean": 0.02, "total": 0.04}
    assert runs["refused"]["wall_ms"]["max"] == 200.0
    assert runs["fault"] == {"n": 0, "passed": 0, "ended_by": {}}
    assert stats([_row("answered", 1.0, ended_by=None)])["ended_by"] == {"unknown": 1}


def test_p95_is_the_nearest_rank_value():
    # The smallest value with at least 95% of the runs at or below it.
    assert p95(list(range(1, 21))) == 19
    assert p95([3.0, 1.0, 2.0]) == 3.0
    assert p95([7.0]) == 7.0


def test_one_unpriced_run_leaves_the_estimate_unknown():
    unpriced = _row("answered", 200.0, est=None, basis="no price for claude/sonnet; no estimate")
    runs = summarize([_row("answered", 100.0, est=0.01, basis=LIST), unpriced])
    assert runs["all"]["est_cost_usd"] is None and runs["answered"]["est_cost_usd"] is None
    assert runs["scripted"] is False
    assert summarize([_row("answered", 100.0), _row("refused", 50.0)])["scripted"] is True


def test_a_run_with_no_model_call_leaves_a_scripted_set_scripted():
    assert pricing.estimate("scripted", 0, 0)[1] == SCRIPTED_BASIS
    # A scripted run that ends before its first model call keeps the
    # tracer's default basis.
    early = _row("refused", 5.0, basis=NO_CALLS_BASIS)
    assert summarize([_row("answered", 100.0), early])["scripted"] is True
    assert summarize([early])["scripted"] is False
    row = _row("answered", 1.0)
    del row["ended_by"]
    assert stats([row])["ended_by"] == {"unknown": 1}


def test_groups_are_answered_refused_and_fault():
    assert group_of(_case(target="2026-11-20")) == "answered"
    assert group_of(_case(expect="unsupported")) == "refused"
    assert group_of(_case(target="2026-11-20", fault={"tool": "get_forecast"})) == "fault"


def test_unpriced_run_gives_na_and_scripted_runs_show_timing_only():
    unpriced = _row("answered", 200.0, est=None, basis="no price for claude/sonnet; no estimate")
    runs = summarize([_row("answered", 100.0, est=0.01, basis=LIST), unpriced])
    assert runs["all"]["est_cost_usd"] is None
    lines = report(runs)
    assert SCRIPTED_LABEL not in lines
    assert "| n/a | n/a |" in lines[2]
    priced = report(summarize([_row("answered", 100.0, est=0.01, basis=LIST)]))
    assert priced[2].endswith("| $0.0100 | $0.0100 | answer 1 |")
    # A group with no runs shows dashes, not zeros.
    assert priced[-1] == "| fault | 0 | 0 | " + " | ".join(["-"] * 10) + " |"
    scripted = report(summarize([_row("answered", 100.0), _row("refused", 50.0)]))
    assert scripted[0] == "scripted stand-in: no tokens, no cost"
    assert "token" not in " ".join(scripted[1:]) and "cost" not in " ".join(scripted[1:])


class _Refuses:
    """Fake engine: raises for the question "crash", else refuses."""

    @staticmethod
    def run(question, as_of, model, store=None):
        """Raise for the crash question; refuse otherwise."""
        if question == "crash":
            raise RuntimeError("engine bug")
        totals = _row("refused", 40.0)["totals"] | {"cost_usd": 0.0}
        return SimpleNamespace(
            answer={"status": "unsupported", "reason": "not Chennai"},
            error=None,
            tool_sequence=[],
            guardrail_notes=[],
            trace_path=None,
            totals=totals,
            ended_by="refusal",
        )


def test_runner_prints_and_saves_the_per_run_summary(tmp_path, monkeypatch, capsys):
    import agent

    monkeypatch.setattr(run_evals, "HERE", tmp_path)
    monkeypatch.setattr(run_evals, "load_dotenv", lambda: None)
    monkeypatch.setattr(run_evals, "setup_logging", lambda: None)
    monkeypatch.setattr(agent, "engine_for", lambda _name: _Refuses)
    case = {
        "as_of": "2026-11-18",
        "question": "Rain in Mumbai?",
        "expect": "unsupported",
        "category": "out_of_scope",
    }
    cases = [{**case, "id": "x1", "question": "crash"}, {**case, "id": "x2"}]
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    out = tmp_path / "docs" / "golden.md"  # a folder that does not exist yet
    assert run_evals.main(["--cases", str(tmp_path / "cases.json"), "--out", str(out)]) == 1
    assert SCRIPTED_LABEL in capsys.readouterr().out
    md = out.read_text(encoding="utf-8")
    assert re.search(r"^- Date: \d{4}-\d{2}-\d{2} ", md, re.M)
    assert "- Model: scripted\n- Engine: graph\n- Cases: 2\n" in md
    assert "- Command: `python -m evals.run_evals --cases " in md
    assert f"{SCRIPTED_LABEL}\n\n| Group |" in md and "| all | 2 | 1 |" in md
    (saved,) = (tmp_path / "results").glob("*.json")
    saved = json.loads(saved.read_text(encoding="utf-8"))
    summary = saved["summary"]
    old_keys = {"engine", "model", "cases", "passed", "beats_raw", "mae_vs_actual", "tokens"}
    assert old_keys | {"latency_ms", "cost_usd"} <= set(summary)
    assert summary["latency_ms"] == {"mean": 40.0, "p95": 40.0}
    assert summary["runs"]["refused"]["ended_by"] == {"crashed": 1, "refusal": 1}
    assert summary["runs"]["refused"]["wall_ms"]["median"] == 40.0
    assert [(r["group"], r.get("ended_by")) for r in saved["cases"]] == [
        ("refused", None),
        ("refused", "refusal"),
    ]
    # The crashed case still counts in its category.
    assert summary["categories"]["out_of_scope"] == {"n": 2, "passed": 1, "failed": ["x1"]}
    assert "## By failure category" in md and "| out_of_scope | 2 | 1 | 50% | x1 |" in md


def test_every_golden_case_has_a_known_category():
    cases = json.loads((run_evals.HERE / "cases.json").read_text(encoding="utf-8"))
    unknown = [c["id"] for c in cases if c.get("category") not in CATEGORIES]
    assert unknown == []


def test_category_table_shows_rates_and_empty_categories():
    rows = [
        {"id": "a", "category": "looped", "passed": True},
        {"id": "b", "category": "looped", "passed": False},
    ]
    cats = by_category(rows)
    assert list(cats) == list(CATEGORIES)
    assert cats["looped"] == {"n": 2, "passed": 1, "failed": ["b"]}
    lines = category_report(cats)
    assert "| looped | 2 | 1 | 50% | b |" in lines
    assert "| wrong_tool | 0 | 0 | no case yet | - |" in lines


def test_runner_refuses_a_case_without_a_known_category(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(run_evals, "load_dotenv", lambda: None)
    monkeypatch.setattr(run_evals, "setup_logging", lambda: None)
    case = {"as_of": "2026-11-18", "question": "Rain in Mumbai?", "expect": "unsupported"}
    cases = [{**case, "id": "x1"}, {**case, "id": "x2", "category": "typo"}]
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    with pytest.raises(SystemExit):
        run_evals.main(["--cases", str(tmp_path / "cases.json")])
    assert "cases without a known category: x1, x2" in capsys.readouterr().err
