"""evals/report.py turns committed result files into evals/REPORT.md; numbers are computed, never typed."""
from evals.report import render, run_stats


def _r(cid, ok, fails=(), cat="flip-flop", split="dev", run=1, s=10.0, tok=1000, cost=0.01):
    return {"id": cid, "run": run, "category": cat, "split": split, "pass": ok, "fails": list(fails),
            "seconds": s, "tokens": tok, "cost_usd": cost, "model_calls": 3}


RUN = {"engine": "fw", "model": "claude", "repeat": 2, "results": [
    _r("R01", True), _r("R01", True, run=2),
    _r("R02", False, ["k: reverts=None, expected 'D-0003'"], run=1), _r("R02", True, run=2),
    _r("R03", False, ["ERROR: model call failed (504)", "missing decision k -> 'x'; got []"], cat="happy path",
       split="heldout", s=60.0, tok=0, cost=0.0),
]}


def test_run_stats_separates_gateway_failures_and_excludes_them_from_averages():
    st = run_stats(RUN)
    assert (st["passed"], st["total"]) == (3, 5)
    assert st["agent_failures"] == 1 and st["gateway_failures"] == 1
    assert st["avg_s"] == 10.0 and st["avg_tokens"] == 1000  # the 504 run is left out of the averages
    assert st["failures"] == {"flip-flop": 1}  # failure categories count agent failures only
    assert st["flaky"] == ["R02"] and st["ci95"] == [0.231, 0.882]


def test_render_contains_the_sections_and_numbers():
    cases = [{"id": "R01", "category": "flip-flop", "split": "dev", "smoke": True},
             {"id": "R03", "category": "happy path", "split": "heldout"}]
    md = render(cases, {"after": ("x.json", RUN)}, calibrations={"claude/opus": {"agree": 25, "n": 26, "false_pass": 0}},
                judged={"after": {"reason": [78, 79], "answer": [27, 27]}})
    for text in ("# Eval report", "Golden set", "| flip-flop | 1 | 0 | 1 |", "after", "3/5", "x.json",
                 "Judge calibration", "25/26", "78/79"):
        assert text in md, text


def test_a_gateway_timeout_does_not_make_a_case_flaky():
    data = {"results": [_r("R13", False, ["ERROR: model call failed (504)"], run=1), _r("R13", True, run=2)]}
    assert run_stats(data)["flaky"] == []


from evals.report import compare  # noqa: E402


def test_compare_lists_fixed_and_regressed_cases_ignoring_gateway_timeouts():
    before = {"results": [_r("R06", False, ["missing decision x"]), _r("R11", True), _r("R12", False, ["missing decision y"]),
                          _r("R13", True)]}
    after = {"results": [_r("R06", True), _r("R11", False, ["k: confirmed_by='P', expected None"]), _r("R12", True),
                         _r("R13", False, ["ERROR: model call failed (504)"])]}
    assert compare(before, after) == {"fixed": ["R06", "R12"], "regressed": ["R11"]}


from evals.report import failing_traces  # noqa: E402


def test_failing_traces_lists_only_agent_failures_with_a_trace(tmp_path):
    t1, t2 = tmp_path / "a.jsonl", tmp_path / "b.jsonl"
    t1.write_text("{}\n")
    data = {"results": [{**_r("R06", False, ["missing decision x"]), "trace": str(t1)},
                        {**_r("R13", False, ["ERROR: model call failed (504)"]), "trace": str(t2)},
                        {**_r("R01", True), "trace": str(t2)},
                        {**_r("R07", False, ["missing decision y"]), "trace": str(tmp_path / "gone.jsonl")}]}
    assert failing_traces(data) == [("R06", 1, t1)]
