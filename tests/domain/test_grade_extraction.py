from datetime import date

from standup_copilot.domain.entities.eval_case import EvalCase, ExpectedItem, TrackerExpectation
from standup_copilot.domain.entities.extraction import Extraction, ExtractedItem
from standup_copilot.domain.entities.tracker_item import TrackerItem
from standup_copilot.domain.usecases.grade_extraction import GradeExtraction
from standup_copilot.domain.usecases.process_transcript import RunResult

D = date(2026, 12, 1)


def act(summary="Ship the report", owner="Ravi", due="unknown", **kw):
    return ExtractedItem(type="action", summary=summary, owner=owner, due_date=due,
                         source_quote="q", **kw)


def case(items, **kw):
    return EvalCase(id="c", meeting_date=D, category="missed-item", items=items, transcript="t", **kw)


def run(*items, **kw):
    return RunResult(extraction=Extraction(meeting_date=D, items=list(items)), **kw)


def grade(c, r, tracker=()):
    return GradeExtraction().grade(c, r, list(tracker))


def row(id, state):
    return TrackerItem(id=id, type="action", summary="s", owner="o", state=state,
                       first_seen=D, last_seen=D, source_quote="q", meeting_date=D)


def test_exact_match_passes():
    res = grade(case([ExpectedItem(type="action", owner="Ravi", summary_keywords=["report"])]),
                run(act(), steps=3, trace_summary={"tokens_in": 10, "tokens_out": 5, "latency_ms": 99}))
    assert res.verdict == "pass" and res.matched == 1 and res.expected == 1
    assert (res.steps, res.tokens_in, res.tokens_out, res.latency_ms) == (3, 10, 5, 99)


def test_missing_trace_keys_are_none():
    res = grade(case([]), run())
    assert res.tokens_in is None and res.latency_ms is None


def test_list_values_accept_alternatives():
    c = case([ExpectedItem(type=["action", "risk"], owner=["Ravi", "unknown"])])
    assert grade(c, run(act(owner="unknown"))).verdict == "pass"
    assert grade(c, run(act(owner="Leo"))).verdict == "fail"


def test_due_date_any_skips_check():
    assert grade(case([ExpectedItem(type="action")]), run(act(due="2026-12-04"))).verdict == "pass"
    strict = case([ExpectedItem(type="action", due_date="2026-12-03")])
    assert grade(strict, run(act(due="2026-12-04"))).verdict == "fail"
    either = case([ExpectedItem(type="action", due_date=["2026-12-03", "unknown"])])
    assert grade(either, run(act(due="unknown"))).verdict == "pass"


def test_keywords_case_insensitive():
    c = case([ExpectedItem(type="action", summary_keywords=["TIME zone"])])
    assert grade(c, run(act(summary="fix the time Zone bug"))).verdict == "pass"
    c2 = case([ExpectedItem(type="action", summary_keywords=["time zone", "api"])])
    assert grade(c2, run(act(summary="fix the time zone bug"))).verdict == "fail"


def test_one_to_one_matching():
    e = ExpectedItem(type="action", owner="Ravi")
    res = grade(case([e, e]), run(act()))
    assert res.verdict == "fail" and res.matched == 1
    assert len([r for r in res.reasons if r.startswith("missing:")]) == 1


def test_most_constrained_first():
    loose = ExpectedItem(type="action")
    tight = ExpectedItem(type="action", owner="Ravi")
    # Input order loose, tight: unsorted greedy would give Ravi's item to `loose`.
    res = grade(case([loose, tight]), run(act(owner="Ravi"), act(owner="Leo")))
    assert res.verdict == "pass", res.reasons
    assert res.matched == 2


def test_wrong_tracker_id_fails_with_ids_in_reason():
    c = case([ExpectedItem(type="blocker", owner="Omar", status="resolved", tracker_id=1,
                           summary_keywords=["migration"])])
    bad = ExtractedItem(type="blocker", summary="DB migration", owner="Omar",
                        source_quote="q", status="resolved", tracker_id=2)
    res = grade(c, run(bad))
    assert res.verdict == "fail"
    assert (
        "missing: blocker owner=Omar status=resolved tracker_id=1 [migration] (got tracker_id=2)"
        in res.reasons
    )


def test_extras_within_tolerance_pass():
    res = grade(case([ExpectedItem(type="action", owner="Ravi")]), run(act(), act(owner="Leo")))
    assert res.verdict == "pass" and res.extras == 1


def test_extras_over_tolerance_fail():
    res = grade(case([ExpectedItem(type="action", owner="Ravi")], max_extra_items=0),
                run(act(), act(summary="Fix the time zone bug", owner="Leo")))
    assert res.verdict == "fail" and res.extras == 1
    assert 'extra: action owner=Leo "Fix the time zone bug"' in res.reasons


def test_optional_items_absorb_extras():
    c = case([ExpectedItem(type="action", owner="Ravi")],
             optional_items=[ExpectedItem(type="action", owner="Leo")], max_extra_items=0)
    res = grade(c, run(act(), act(owner="Leo")))
    assert res.verdict == "pass" and res.extras == 0


def test_tracker_after_mismatch_fails():
    c = case([], tracker_after=TrackerExpectation(open_ids=[3, 4], resolved_ids=[1], row_count=3))
    res = grade(c, run(), [row(3, "open"), row(4, "open"), row(6, "open")])
    assert "tracker: open_ids expected [3, 4] got [3, 4, 6]" in res.reasons
    assert "tracker: resolved_ids expected [1] got []" in res.reasons
    assert grade(c, run(), [row(3, "open"), row(4, "open"), row(1, "resolved")]).verdict == "pass"
    bad_count = case([], tracker_after=TrackerExpectation(row_count=5))
    assert "tracker: row_count expected 5 got 0" in grade(bad_count, run()).reasons


def test_run_error_is_error_verdict():
    res = grade(case([ExpectedItem(type="action")]), RunResult(extraction=None, error="boom"))
    assert res.verdict == "error" and res.reasons == ["boom"]


def test_trace_location_copied_for_graded_and_error_runs():
    c = case([ExpectedItem(type="action", owner="Ravi")])
    ok = grade(c, run(act(), trace_location="traces/a.jsonl"))
    err = grade(c, RunResult(extraction=None, error="boom", trace_location="traces/b.jsonl"))
    assert ok.trace_location == "traces/a.jsonl"
    assert err.verdict == "error" and err.trace_location == "traces/b.jsonl"
