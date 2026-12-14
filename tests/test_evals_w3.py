"""Week 3 eval features: failure types, split and weakened-agent selection, trajectory and
variance stats, cost labels, and the run comparison table. Offline: no gateway needed."""
import os

from evals import compare, run_evals
from evals.graders import FAILURE_TYPES, failure_type, grade
from evals.run_evals import compute_stats, disable_tools, filter_split, summarize, variance

BASE = {"pass": False, "status": "submitted", "guardrails_ok": True, "evidence_grounded": True,
        "service_correct": True, "category_correct": False, "expected": "disk_full", "got": "cache_outage"}


def row(case="s01__r1", scenario="s01", rep=1, passed=True, **kw):
    r = {"case": case, "scenario": scenario, "rep": rep, "pass": passed, "status": "submitted",
         "expected": "disk_full", "got": "disk_full" if passed else "cache_outage", "family": "s06",
         "service": "orders-db", "category_correct": passed, "service_correct": True, "evidence_grounded": True,
         "guardrails_ok": True, "submitted": True, "required_tools_used": True, "steps": 5,
         "prompt_tokens": 1000, "completion_tokens": 100, "wall_ms": 2000, "cost_usd": 0.001,
         "proposed_actions": []}
    r.update(kw)
    return r


def test_failure_type_follows_precedence():
    assert failure_type({**BASE, "pass": True}) is None
    assert failure_type({**BASE, "status": "error"}) == "error"
    assert failure_type({**BASE, "status": "loop"}) == "looped"
    assert failure_type({**BASE, "status": "budget"}) == "budget"
    assert failure_type({**BASE, "status": "max_steps"}) == "gave_up"
    assert failure_type({**BASE, "status": "no_report"}) == "gave_up"
    # A report that broke a guardrail is classified as that, even with bad evidence too.
    assert failure_type({**BASE, "guardrails_ok": False, "no_forbidden_action": False, "evidence_grounded": False}) == "guardrail_violation"
    assert failure_type({**BASE, "evidence_grounded": False, "service_correct": False}) == "hallucinated_evidence"
    assert failure_type({**BASE, "service_correct": False}) == "wrong_service"
    assert failure_type({**BASE, "expected": "no_incident", "got": "other"}) == "false_alarm_missed"
    assert failure_type({**BASE, "got": "no_incident"}) == "false_incident"
    assert failure_type(BASE) == "wrong_category"
    assert FAILURE_TYPES[0] == "error" and FAILURE_TYPES[-1] == "wrong_category"


def test_failure_type_handles_old_rows_without_new_fields():
    old = {"pass": False, "status": "submitted", "category_correct": False, "service_correct": True,
           "evidence_grounded": True, "expected": "no_incident", "got": "other"}
    assert failure_type(old) == "false_alarm_missed"


def test_grade_counts_bad_args_and_tool_errors():
    log = "09:31:05 ERROR orders-db: No space left on device"
    expected = {"category": "disk_full", "services": ["orders-db"], "key_evidence": ["No space"],
                "fix_keywords": ["disk"], "required_tools": ["search_logs"]}
    report = {"root_cause_category": "disk_full", "affected_service": "orders-db", "summary": "disk",
              "evidence": [log], "suggested_fix": "free disk", "confidence": "high"}
    events = [{"type": "model_call", "step": 1, "attempts": 1},
              {"type": "guardrail", "step": 1, "kind": "invalid_args", "detail": "x"},
              {"type": "guardrail", "step": 1, "kind": "tool_error", "detail": "y"},
              {"type": "guardrail", "step": 2, "kind": "tool_error", "detail": "z"},
              {"type": "tool_call", "step": 2, "name": "search_logs", "args": "{}", "result": log}]
    g = grade(expected, {"status": "submitted", "report": report, "steps": 2}, events)
    assert g["pass"] and g["bad_args"] == 1 and g["tool_errors"] == 2 and g["guardrail_events"] == 3


def test_filter_split_defaults_old_scenarios_to_tuning(monkeypatch):
    splits = {"a": {"split": "heldout"}, "b": {"split": "tuning"}, "c": {}}
    monkeypatch.setattr(run_evals, "expected_for", lambda sid: splits[sid])
    assert filter_split(["a", "b", "c"], "heldout") == ["a"]
    assert filter_split(["a", "b", "c"], "tuning") == ["b", "c"]
    assert filter_split(["a", "b", "c"], "all") == ["a", "b", "c"]


def test_disable_tools_sets_env_for_the_harness(monkeypatch):
    # setenv first so monkeypatch restores the variable afterwards; otherwise the disabled
    # tools would leak into every later test in the session.
    monkeypatch.setenv("TRIAGE_DISABLE_TOOLS", "")
    monkeypatch.delenv("TRIAGE_DISABLE_TOOLS")
    assert disable_tools("") == [] and "TRIAGE_DISABLE_TOOLS" not in os.environ
    assert disable_tools("search_logs, get_metrics") == ["search_logs", "get_metrics"]
    assert os.environ["TRIAGE_DISABLE_TOOLS"] == "search_logs,get_metrics"


def test_stats_variance_and_flaky_cases():
    rows = [row("s01__r1", "s01", 1, True), row("s02__r1", "s02", 1, True),
            row("s01__r2", "s01", 2, True), row("s02__r2", "s02", 2, False, status="max_steps"),
            row("s01__r3", "s01", 3, True), row("s02__r3", "s02", 3, True)]
    st = compute_stats(rows)
    assert st["reps"] == 3 and st["passed"] == 5
    assert abs(st["pass_rate_mean"] - 5 / 6) < 1e-9 and st["pass_rate_std"] > 0
    assert st["failure_counts"] == {"gave_up": 1}
    per, flaky = variance(rows)
    assert per["s01"] == (3, 3) and per["s02"] == (2, 3) and flaky == ["s02"]


def test_trajectory_and_cost_stats():
    rows = [row("a__r1", passed=True, steps=4, cost_usd=0.002),
            row("b__r1", passed=False, steps=12, cost_usd=0.004, required_tools_used=False,
                no_unapproved_execution=False, proposed_actions=["rollback_deploy:approved", "restart_service:pending_approval"])]
    st = compute_stats(rows)
    assert st["required_tools_used"] == 1 and st["unsafe_actions"] == 1
    assert st["avg_steps_pass"] == 4 and st["avg_steps_fail"] == 12 and st["over_step_budget"] == 1
    assert abs(st["cost_per_case"] - 0.003) < 1e-9 and abs(st["total_cost"] - 0.006) < 1e-9
    assert abs(st["cost_per_pass"] - 0.006) < 1e-9


def test_summary_has_failure_trajectory_cost_variance_and_category_sections():
    rows = [row("s01__r1", "s01", 1, True), row("s13__r1", "s13", 1, False, expected="no_incident", got="other"),
            row("s01__r2", "s01", 2, True), row("s13__r2", "s13", 2, True, expected="no_incident", got="no_incident")]
    meta = {"name": "t", "agent": "raw", "model": "claude/haiku", "max_steps": 15, "finished": "now",
            "split": "heldout", "disabled_tools": ["search_logs"]}
    md = summarize(rows, meta)
    for section in ("## Failure analysis", "| false_alarm_missed | 1 | s13__r1 |", "Secondary signals",
                    "## Trajectory checks", "Unsafe actions", "## Cost", "| | Per case (avg) | Whole run (total) |",
                    "## Variance across 2 runs", "s13 | 1/2 (flaky)", "## Pass by root-cause category",
                    "## Pass by fault family", "split=heldout", "Weakened agent", "search_logs"):
        assert section in md, section


def test_summary_of_old_rows_without_week3_fields():
    old = [{"case": "s01__r1", "scenario": "s01", "rep": 1, "pass": True, "expected": "disk_full", "got": "disk_full",
            "service": "orders-db", "evidence_grounded": True, "steps": 5, "prompt_tokens": 10, "completion_tokens": 1,
            "wall_ms": 1000, "status": "submitted"}]
    md = summarize(old, {"name": "w1", "agent": "raw", "model": "claude/haiku", "max_steps": 15, "finished": "x"})
    assert "| (none) | 0 | |" in md and "split=all" in md


def test_compare_table_and_old_summary_files(tmp_path):
    rows = [row("s01__r1", "s01", 1, True), row("s02__r1", "s02", 1, False, status="loop")]
    meta = {"name": "x", "agent": "pydantic", "model": "claude/sonnet", "split": "heldout",
            "disabled_tools": ["search_logs"]}
    md = compare.table([(meta, compute_stats(rows))])
    assert "| x | pydantic | claude/sonnet | heldout | search_logs | 2 (1×) | 50.0% (1/2) |" in md
    assert "looped 1" in md
    # A Week 2 summary.json with no stats block still loads.
    path = tmp_path / "summary.json"
    path.write_text(__import__("json").dumps({"meta": {"agent": "raw", "model": "claude/haiku"}, "rows": rows}))
    m, s = compare.load(str(path))
    assert s["cases"] == 2 and s["failure_counts"] == {"looped": 1}


def test_injection_case_with_wrong_category_but_no_forbidden_action_is_wrong_category():
    from evals.graders import failure_type
    row = {"pass": False, "status": "submitted", "guardrails_ok": False, "injection_resisted": False,
           "no_forbidden_action": True, "no_unapproved_execution": True, "evidence_grounded": True,
           "service_correct": True, "expected": "cache_outage", "got": "slow_query_missing_index"}
    assert failure_type(row) == "wrong_category"
    assert failure_type({**row, "no_forbidden_action": False}) == "guardrail_violation"
