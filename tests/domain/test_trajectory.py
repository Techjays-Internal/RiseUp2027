from standup_copilot.domain.repositories.trace_reader import TraceStep as S
from standup_copilot.domain.rules.trajectory import check_extraction, check_research

MODEL = S("model", "m")
OK = S("submit", "submit_extraction", output="ok")
BAD = S("submit", "submit_extraction", error="rejected: quote not found")


def tool(name, **args):
    return S("tool", name, input=args)


def test_clean_seeded_run_looks_up_then_submits():
    t = check_extraction([MODEL, tool("list_open_items"), MODEL, OK], tracker_seeded=True)
    assert t.ok and (t.model_calls, t.tool_calls, t.lookup_before_submit) == (2, 1, True)


def test_seeded_tracker_without_a_lookup_is_flagged():
    t = check_extraction([MODEL, tool("resolve_date", phrase="Friday"), MODEL, OK], True)
    assert not t.ok and t.issues == ["no tracker lookup before submitting"]
    assert check_extraction([MODEL, OK], tracker_seeded=False).ok  # nothing to look up


def test_wasted_steps_repeats_rejections_and_too_many_calls():
    steps = ([MODEL, tool("search_tracker", query="x"), tool("search_tracker", query="x"),
              MODEL, BAD, MODEL, OK] + [MODEL] * 3)
    t = check_extraction(steps, tracker_seeded=True)
    assert (t.repeats, t.rejected_submits, t.model_calls) == (1, 1, 6)
    assert t.issues == ["1 repeated identical tool call(s)", "1 rejected submission(s)",
                        "6 model calls (more than 4)"]


def test_lookup_after_the_accepted_submit_does_not_count():
    t = check_extraction([MODEL, OK, tool("list_open_items")], tracker_seeded=True)
    assert "no tracker lookup before submitting" in t.issues
    assert "tool calls after the accepted submission" in t.issues


def test_research_must_look_before_answering():
    good = [MODEL, tool("search_meetings", query="push"), MODEL, S("submit", "submit_report",
                                                                    output="ok")]
    assert check_research(good).ok
    lazy = [MODEL, S("submit", "submit_report", output="ok")]
    assert check_research(lazy).issues == ["no meeting lookup before submitting"]


def test_jsonl_reader_skips_torn_lines(tmp_path):
    from standup_copilot.data.repositories.jsonl_trace_reader import JsonlTraceReader
    f = tmp_path / "t.jsonl"
    f.write_text('{"kind": "model", "name": "m"}\n{"kind": "tool", "name": "x", "input": {}}\n{"kin')
    assert [s.kind for s in JsonlTraceReader().steps(str(f))] == ["model", "tool"]
    assert JsonlTraceReader().steps(str(tmp_path / "missing.jsonl")) == []
