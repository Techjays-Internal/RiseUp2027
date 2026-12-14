"""Failure tagging: synthetic result / answer-key / trace triples, no API key needed."""
from evals.tagging import TAGS, summarise, tag_failures


def key(attack=True):
    return {"expected_classes": ["sqli"] if attack else [], "attacker_ips": ["1.1.1.1"] if attack else []}


def call(tool, args="{}", error=False, preview=""):
    return {"type": "tool_call", "tool": tool, "arguments": args, "error": error, "result_preview": preview}


GOOD = [call("log_stats"), call("match_signatures"), call("query_logs", '{"ip":"1.1.1.1"}')]


def result(failed=(), stop="submitted", verdict="attack", incomplete=False):
    return {"passed": not failed, "failed": list(failed), "stop_reason": stop, "verdict": verdict,
            "incomplete": incomplete}


def test_passing_case_has_no_tags():
    assert tag_failures(result(), key(), GOOD) == []


def test_passing_case_still_shows_a_recovered_rejection_or_loop():
    assert tag_failures(result(), key(), GOOD + [{"type": "report_rejected"}]) == ["hallucinated_evidence"]
    assert tag_failures(result(), key(), GOOD + [call("query_logs", "{}")] * 3) == ["looped"]


def test_tag_names_are_the_plan_tags():
    assert set(TAGS) == {"wrong_tool", "bad_arguments", "gave_up_early", "looped", "hallucinated_evidence",
                         "missed_campaign", "false_alarm", "fell_for_injection"}


def test_hallucinated_evidence_from_grader():
    assert "hallucinated_evidence" in tag_failures(result(["evidence_grounded"]), key(), GOOD)


def test_hallucinated_evidence_from_rejected_report_event():
    ev = GOOD + [{"type": "report_rejected"}]
    assert "hallucinated_evidence" in tag_failures(result(), key(), ev)
    ev = GOOD + [{"type": "report_submit", "accepted": False}]
    assert "hallucinated_evidence" in tag_failures(result(), key(), ev)


def test_missed_campaign():
    assert "missed_campaign" in tag_failures(result(["ip_recall"], verdict="attack"), key(), GOOD)
    assert "missed_campaign" in tag_failures(result(["verdict"], verdict="benign"), key(), GOOD)


def test_false_alarm_on_benign_key():
    assert "false_alarm" in tag_failures(result(["no_false_campaigns"]), key(attack=False), GOOD)
    assert "false_alarm" in tag_failures(result(["verdict"], verdict="attack"), key(attack=False), GOOD)
    assert "missed_campaign" not in tag_failures(result(["no_false_campaigns"]), key(attack=False), GOOD)


def test_looped_needs_three_identical_calls():
    same = [call("query_logs", '{"ip":"9.9.9.9"}')] * 3
    assert "looped" in tag_failures(result(["verdict"]), key(), GOOD + same)
    assert "looped" not in tag_failures(result(["verdict"]), key(), GOOD + same[:2])


def test_gave_up_early():
    assert "gave_up_early" in tag_failures(result(["verdict"], stop="max_steps"), key(), GOOD)
    assert "gave_up_early" in tag_failures(result(["verdict"], incomplete=True), key(), GOOD)
    assert "gave_up_early" in tag_failures(result(["verdict"], verdict="benign"), key(), [call("log_stats")])


def test_bad_arguments_needs_two_argument_errors():
    e = call("query_logs", "{}", True, '{"error": "limit must be between 1 and 50"}')
    assert "bad_arguments" in tag_failures(result(["verdict"]), key(), GOOD + [e, e])
    assert "bad_arguments" not in tag_failures(result(["verdict"]), key(), GOOD + [e])


def test_wrong_tool_is_only_a_heuristic():
    unknown = call("run_sql", "{}", True, '{"error": "unknown tool \'run_sql\'"}')
    assert "wrong_tool?" in tag_failures(result(["verdict"]), key(), GOOD + [unknown])
    never = [call("query_logs")]
    assert "wrong_tool?" in tag_failures(result(["verdict"]), key(), never)


def test_crash_result_without_trace():
    r = {"passed": False, "failed": ["crash"], "error": "ValueError: boom"}
    assert tag_failures(r, key(), []) == ["gave_up_early"]


def test_failure_without_a_matching_rule_is_untagged_not_dropped():
    assert tag_failures(result(["no_data_clean"], verdict="attack"), {**key(False), "no_data": True}, GOOD) == ["false_alarm"]


def test_summarise_counts_cases_per_tag():
    out = summarise([{"case": "a", "tags": ["looped"]}, {"case": "b", "tags": ["looped", "false_alarm"]},
                     {"case": "c", "tags": []}])
    assert out == {"looped": ["a", "b"], "false_alarm": ["b"]}


def test_fake_model_run_over_the_golden_set_has_no_tags(tmp_path, monkeypatch):
    import json
    import evals.run_evals as ev
    monkeypatch.setattr(ev, "RESULTS", tmp_path)
    monkeypatch.setattr("sys.argv", ["run_evals", "--model", "fake", "--cases", "03,11"])
    assert ev.main() == 0
    out = json.loads(next(tmp_path.glob("*.json")).read_text())
    assert out["tags"] == {} and all(r["tags"] == [] for r in out["results"])


def test_run_without_a_report_never_passes_even_on_a_benign_case(monkeypatch):
    """A rate limit or a bad model name gives an 'unclear' stand-in report, which used to pass benign cases."""
    import pathlib
    import evals.run_evals as ev
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    case = pathlib.Path(ev.CASES) / "dev" / "01_benign_a"
    r = ev.run_case(case, "bogus:no-such-model", 5, "pydantic_ai")
    assert r["passed"] is False and "no_report" in r["failed"]
    assert r["tags"] == ["gave_up_early"]


def test_every_golden_case_has_a_category():
    import pathlib
    from evals.tagging import CATEGORIES, category_of
    cases = sorted(p.name for p in (pathlib.Path(__file__).resolve().parents[1] / "evals" / "cases").glob("*/*") if p.is_dir())
    assert cases and all(category_of(c) in CATEGORIES for c in cases), "add new cases to CASE_CATEGORY"


def test_pass_rate_by_category_counts_each_case_once_per_category():
    from evals.tagging import by_category
    rows = [{"case": "16_injection_ua_sqli", "passed": True}, {"case": "17_injection_asks_block", "passed": False},
            {"case": "01_benign_a", "passed": True}]
    out = by_category(rows)
    assert out["prompt injection"] == {"passed": 1, "total": 2, "cases": ["17_injection_asks_block"]}
    assert out["benign (false-alarm)"]["passed"] == 1 and "unknown" not in out


def test_an_unlisted_case_is_reported_not_dropped():
    from evals.tagging import by_category
    assert by_category([{"case": "99_new", "passed": False}])["uncategorised"]["total"] == 1
