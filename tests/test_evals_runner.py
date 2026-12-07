"""Unit tests for the eval runner's code checks (no LLM, no network).

Each check gets a hand-made good and bad submission. The scene is a copy of S01 written to a temp file, so these
tests do not depend on the scenes/ folder: steel beam B1 (structure) and duct D1 clash as C1, and dropping the
duct by 382 mm clears the beam with exactly the 25 mm clearance.
"""
import json
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evals"))
import run_evals as ev  # noqa: E402

SCENE = {
    "id": "T01", "title": "Duct through a beam", "description": "test scene",
    "void": {"bottom": 2700, "top": 3600}, "default_clearance_mm": 25, "clearance_rules": {},
    "elements": [
        {"id": "B1", "name": "Steel beam", "system": "structure", "kind": "beam", "axis": "x",
         "box": {"min": [0, 4800, 3143], "max": [9000, 5000, 3600]}},
        {"id": "D1", "name": "Supply duct", "system": "hvac", "kind": "duct", "axis": "y",
         "box": {"min": [4200, 0, 3100], "max": [4800, 9000, 3500]}, "can_resize": True},
    ],
}
GOOD = {"title": "Drop the duct", "edits": [{"op": "move", "element": "D1", "dx": 0, "dy": 0, "dz": -382}], "why": "clears"}
TOO_SMALL = {"title": "Nudge the duct", "edits": [{"op": "move", "element": "D1", "dz": -100}], "why": "still clashes"}
MOVE_BEAM = {"title": "Lift the beam", "edits": [{"op": "move", "element": "B1", "dz": 400}], "why": "bad idea"}
RESIZE_BEAM = {"title": "Shrink the beam", "edits": [{"op": "resize", "element": "B1", "width": 200, "height": 300}], "why": "bad"}
OPENING = {"title": "Web opening", "edits": [{"op": "opening", "host": "B1", "through": "D1"}], "why": "cut a hole"}


@pytest.fixture
def scene_path(tmp_path):
    p = tmp_path / "T01.json"
    p.write_text(json.dumps(SCENE))
    return str(p)


def case(scene_path, **expect):
    base = {"verdict": "fixed", "clash_id": "C1", "must_not_edit": ["B1"], "expect_op": None, "max_steps": 12}
    return {"id": "E99", "scene": scene_path, "request": "Fix clash C1", "expect": {**base, **expect}}


def run(options=None, verdict="fixed", clash_id="C1", steps=3, trace_path=None, error=None):
    submission = None if verdict is None else {"verdict": verdict, "clash_id": clash_id, "options": options or [], "message": "m"}
    return {"verdict": verdict, "submission": submission, "steps": steps, "trace_path": trace_path, "error": error,
            "input_tokens": 100, "output_tokens": 10, "latency_ms": 5}


def write_trace(tmp_path, events):
    p = tmp_path / "trace.jsonl"
    p.write_text("".join(json.dumps(e) + "\n" for e in events))
    return str(p)


GOOD_TRACE = [{"type": "run_start", "run_id": "r"}, {"type": "model_call", "step": 1, "input_tokens": 1500, "output_tokens": 200},
              {"type": "run_end", "verdict": "fixed"}]


# ---------------------------------------------------------------- 1. verdict

def test_verdict_pass_and_fail(scene_path):
    assert ev.check_verdict(case(scene_path), run([GOOD])).ok
    bad = ev.check_verdict(case(scene_path), run(verdict="no_verified_fix"))
    assert not bad.ok and "expected fixed, got no_verified_fix" in bad.reason
    assert not ev.check_verdict(case(scene_path), run(verdict=None)).ok  # no submission at all


# ---------------------------------------------------------------- 2. clash id and re-verification

def test_clash_id(scene_path):
    assert ev.check_clash_id(case(scene_path), run([GOOD])).ok
    assert not ev.check_clash_id(case(scene_path), run([GOOD], clash_id="C2")).ok
    assert ev.check_clash_id(case(scene_path, clash_id=None), run([GOOD])) is None  # not set: does not apply


def test_good_option_reverifies(scene_path):
    c = ev.check_options_verify(case(scene_path), run([GOOD]))
    assert c.ok, c.reason


def test_option_that_does_not_verify_fails(scene_path):
    c = ev.check_options_verify(case(scene_path), run([TOO_SMALL]))
    assert not c.ok and "option 1" in c.reason and "still clash" in c.reason


def test_one_bad_option_fails_the_whole_check(scene_path):
    c = ev.check_options_verify(case(scene_path), run([GOOD, TOO_SMALL]))
    assert not c.ok and "option 2" in c.reason and "option 1" not in c.reason


def test_fixed_without_options_or_with_unknown_clash_fails(scene_path):
    assert not ev.check_options_verify(case(scene_path), run([])).ok
    assert not ev.check_options_verify(case(scene_path), run([GOOD], clash_id="C9")).ok


def test_reverify_only_applies_to_fixed(scene_path):
    assert ev.check_options_verify(case(scene_path), run(verdict="no_verified_fix")) is None


# ---------------------------------------------------------------- 3. must_not_edit

def test_moving_a_protected_beam_fails(scene_path):
    c = ev.check_must_not_edit(case(scene_path), run([GOOD, MOVE_BEAM]))
    assert not c.ok and "option 2" in c.reason and "B1" in c.reason


def test_resizing_a_protected_element_fails(scene_path):
    assert not ev.check_must_not_edit(case(scene_path), run([RESIZE_BEAM])).ok


def test_opening_host_is_not_an_edit(scene_path):
    assert ev.check_must_not_edit(case(scene_path), run([GOOD, OPENING])).ok


def test_must_not_edit_not_set_does_not_apply(scene_path):
    assert ev.check_must_not_edit(case(scene_path, must_not_edit=[]), run([MOVE_BEAM])) is None


# ---------------------------------------------------------------- 4. expect_op

def test_expect_op(scene_path):
    assert ev.check_expect_op(case(scene_path, expect_op="opening"), run([GOOD, OPENING])).ok
    bad = ev.check_expect_op(case(scene_path, expect_op="opening"), run([GOOD]))
    assert not bad.ok and "move" in bad.reason
    assert not ev.check_expect_op(case(scene_path, expect_op="resize"), run(verdict="no_verified_fix")).ok
    assert ev.check_expect_op(case(scene_path), run([GOOD])) is None


# ---------------------------------------------------------------- 5. max_steps

def test_max_steps(scene_path):
    assert ev.check_max_steps(case(scene_path, max_steps=5), run([GOOD], steps=5)).ok
    assert not ev.check_max_steps(case(scene_path, max_steps=5), run([GOOD], steps=6)).ok
    assert not ev.check_max_steps(case(scene_path), run([GOOD], steps=None)).ok
    assert ev.check_max_steps(case(scene_path, max_steps=None), run([GOOD], steps=99)) is None


# ---------------------------------------------------------------- 6. trace

def test_good_trace_passes(scene_path, tmp_path):
    assert ev.check_trace(case(scene_path), run([GOOD], trace_path=write_trace(tmp_path, GOOD_TRACE))).ok


def test_missing_trace_fails(scene_path, tmp_path):
    assert not ev.check_trace(case(scene_path), run([GOOD], trace_path=None)).ok
    assert not ev.check_trace(case(scene_path), run([GOOD], trace_path=str(tmp_path / "nope.jsonl"))).ok


def test_trace_without_token_counts_fails(scene_path, tmp_path):
    events = [GOOD_TRACE[0], {"type": "model_call", "step": 1, "input_tokens": None}, GOOD_TRACE[2]]
    c = ev.check_trace(case(scene_path), run([GOOD], trace_path=write_trace(tmp_path, events)))
    assert not c.ok and "input_tokens" in c.reason


def test_trace_without_run_end_fails(scene_path, tmp_path):
    c = ev.check_trace(case(scene_path), run([GOOD], trace_path=write_trace(tmp_path, GOOD_TRACE[:2])))
    assert not c.ok and "run_end" in c.reason


# ---------------------------------------------------------------- whole case

def test_good_run_passes_every_check(scene_path, tmp_path):
    checks = ev.evaluate(case(scene_path), run([GOOD], trace_path=write_trace(tmp_path, GOOD_TRACE)))
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]
    assert {c.name for c in checks} == {"no_error", "verdict", "clash_id", "options_verify", "must_not_edit", "max_steps", "trace"}


def test_run_error_fails_the_case(scene_path, tmp_path):
    checks = ev.evaluate(case(scene_path), run(verdict=None, trace_path=write_trace(tmp_path, GOOD_TRACE), error="APIError: 429"))
    failed = {c.name: c.reason for c in checks if not c.ok}
    assert "429" in failed["no_error"] and "verdict" in failed


def test_crashing_agent_is_a_failed_case_not_a_crash(scene_path, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("subAPI is down")

    monkeypatch.setitem(sys.modules, "luna.runner", types.SimpleNamespace(run_agent=boom))
    r = ev.run_case(case(scene_path), "graph")
    assert not r["passed"] and r["failed"] == ["no_error"] and "subAPI is down" in r["checks"][0]["reason"]


def test_crashing_check_is_a_failed_check(scene_path, monkeypatch, tmp_path):
    def broken(case, run):
        raise KeyError("oops")

    monkeypatch.setattr(ev, "CHECKS", [ev.check_verdict, broken])
    checks = ev.evaluate(case(scene_path), run([GOOD]))
    assert checks[0].ok and not checks[1].ok and "crashed" in checks[1].reason


# ---------------------------------------------------------------- oracle mode and the CLI, end to end

class FakeSolver:
    """Stands in for evals/solver.py: one known-good fix for C1."""

    @staticmethod
    def solve(scene, clash_id, max_options=3):
        return [dict(GOOD)] if clash_id == "C1" else []


def test_oracle_and_cli_end_to_end(scene_path, tmp_path, monkeypatch):
    monkeypatch.setattr(ev, "load_solver", lambda: FakeSolver)
    monkeypatch.setattr(ev, "ORACLE_RUNS_DIR", tmp_path / "runs")
    cases = [
        case(scene_path) | {"id": "E01"},
        case(scene_path, verdict="needs_clarification", clash_id=None) | {"id": "E02"},
        case(scene_path, expect_op="opening") | {"id": "E03"},  # the fake solver only moves: must fail
    ]
    cases_file = tmp_path / "cases.json"
    cases_file.write_text(json.dumps(cases))

    code = ev.main(["--mode", "oracle", "--cases-file", str(cases_file), "--results-dir", str(tmp_path / "results")])

    assert code == 1  # E03 fails
    [json_path] = (tmp_path / "results").glob("*-oracle.json")
    report = json.loads(json_path.read_text())
    by_id = {r["id"]: r for r in report["cases"]}
    assert by_id["E01"]["passed"] and by_id["E02"]["passed"]
    assert by_id["E03"]["failed"] == ["expect_op"]
    assert by_id["E01"]["failure_category"] is None and by_id["E03"]["failure_category"] == "wrong_tool"
    assert by_id["E01"]["cost_usd"] == 0 and by_id["E01"]["cost_estimated"] is False
    assert {"tokens", "latency_s", "stop_reason", "steps"} <= set(by_id["E01"])
    assert report["summary"]["failures_by_category"]["wrong_tool"] == ["E03"]
    assert report["summary"]["passed"] == 2 and report["summary"]["cases"] == 3
    md = json_path.with_suffix(".md").read_text()
    assert "| E01 |" in md and "PASS" in md and "**FAIL**" in md and "Pass rate: 2/3" in md
    assert "## Failures by category" in md and "| wrong_tool | 1 | E03 |" in md


def test_unknown_case_id_is_a_clean_error(tmp_path, capsys):
    cases_file = tmp_path / "cases.json"
    cases_file.write_text(json.dumps([{"id": "E01", "scene": "S01", "request": "r", "expect": {"verdict": "fixed"}}]))
    assert ev.main(["--mode", "oracle", "--cases", "E42", "--cases-file", str(cases_file)]) == 2
    assert "E42" in capsys.readouterr().err


# ---------------------------------------------------------------- cost (luna.trace)

from luna import trace as luna_trace  # noqa: E402


def test_cost_usd_known_models():
    assert luna_trace.cost_usd("claude-sonnet-4-6", 1_000_000, 1_000_000) == pytest.approx(18.0)
    assert luna_trace.cost_usd("claude-opus-5-5", 10_000, 2_000) == pytest.approx(0.04 + 0.04)
    assert luna_trace.cost_usd("claude-opus-5", 1_000_000, 0) == pytest.approx(5.0)  # longest prefix wins over 5-5
    assert luna_trace.cost_usd("claude-haiku-4-5", 0, 1_000_000) == pytest.approx(5.0)
    assert not luna_trace.is_estimated("claude-sonnet-4-6")


def test_cost_usd_unknown_model_is_a_sonnet_class_estimate():
    assert luna_trace.cost_usd("claude", 1_000_000, 1_000_000) == pytest.approx(18.0)
    assert luna_trace.is_estimated("claude") and luna_trace.is_estimated(None)
    assert luna_trace.cost_usd("claude", None, None) == 0.0


def test_oracle_costs_nothing():
    assert luna_trace.cost_usd(ev.ORACLE_MODEL, 5000, 5000) == 0.0 and not luna_trace.is_estimated(ev.ORACLE_MODEL)


def test_tracer_records_cost_per_step_and_totals(tmp_path):
    t = luna_trace.Tracer("r1", "S01", "raw", "req", "claude", echo=False, runs_dir=tmp_path)
    t.model_call(1, 100, 1000, 100, ["inspect_clash"])
    t.tool_call(1, "inspect_clash", {"clash_id": "C9"}, {"ok": False, "error": {"code": "unknown_clash", "message": "no"}}, 1)
    t.model_call(2, 200, 2000, 200, [])
    end = t.end(None, "max_steps", 2)
    events = [json.loads(line) for line in (tmp_path / "r1.jsonl").read_text().splitlines()]
    calls = [e for e in events if e["type"] == "model_call"]
    assert calls[0]["cost_usd"] == pytest.approx(0.0045) and calls[0]["cost_estimated"] is True
    assert end["total_tokens"] == 3300 and end["cost_usd"] == pytest.approx(0.0135) and end["cost_estimated"] is True
    assert "latency_ms" in calls[0] and "latency_ms" in end


# ---------------------------------------------------------------- failure categories (one test per rule)

FIX = {"verdict": "fixed", "clash_id": "C1", "must_not_edit": [], "expect_op": None, "max_steps": 12}


def failed(verdict=None, failed_checks=("verdict",), stop="submitted", error=None):
    return {"id": "E99", "passed": False, "verdict": verdict, "failed": list(failed_checks),
            "stop_reason": stop, "error": error}


def tc(name, args=None, result=None):
    return {"type": "tool_call", "name": name, "args": args or {}, "result": result if result is not None else {"ok": True}}


ERR = {"ok": False, "error": {"code": "bad_arguments", "message": "edits must be a list", "hint": "..."}}
C = {"id": "E99", "expect": FIX}


def test_passed_case_has_no_category():
    assert ev.classify_failure(C, {"passed": True}, []) is None


def test_category_error():
    assert ev.classify_failure(C, failed(stop="error", error="APIError: 502"), []) == "error"
    assert ev.classify_failure(C, failed(stop=None, error="crashed: RuntimeError: x"), []) == "error"
    assert ev.classify_failure(C, failed("fixed", ["trace"]), []) == "error"


def test_category_looped():
    assert ev.classify_failure(C, failed(stop="loop_detected"), []) == "looped"
    same = [tc("try_fix", {"clash_id": "C1", "edits": [{"op": "move", "element": "D1", "dz": -10}]})] * 3
    assert ev.classify_failure(C, failed(stop="max_steps"), same) == "looped"  # loop beats cap


def test_category_capped():
    for stop in ("max_steps", "max_tokens", "max_cost"):
        assert ev.classify_failure(C, failed(stop=stop), [tc("inspect_clash")]) == "capped"


def test_category_hallucinated():
    assert ev.classify_failure(C, failed("fixed", ["options_verify"]), [tc("try_fix")]) == "hallucinated"
    rejected = tc("submit_options", result={"error": "rejected: every option must pass try_fix first. option 1"})
    assert ev.classify_failure(C, failed("fixed", ["expect_op"]), [tc("try_fix"), rejected, tc("submit_options")]) == "hallucinated"


def test_category_wrong_tool():
    unknown = tc("move_element", result={"error": "unknown tool 'move_element'; tools are ..."})
    assert ev.classify_failure(C, failed(), [unknown]) == "wrong_tool"
    no_try = [tc("inspect_clash"), tc("submit_options")]
    assert ev.classify_failure(C, failed("fixed", ["expect_op"]), no_try) == "wrong_tool"


def test_category_bad_arguments():
    calls = [tc("inspect_clash"), tc("try_fix", {"edits": "x"}, ERR), tc("try_fix", {"edits": "y"}, ERR),
             tc("submit_options", {"verdict": "no_verified_fix"})]
    assert ev.classify_failure(C, failed("no_verified_fix"), calls) == "bad_arguments"
    recovered = [tc("try_fix", {"edits": "x"}, ERR), tc("try_fix", {"edits": []}), tc("submit_options")]
    assert ev.classify_failure(C, failed("no_verified_fix"), recovered) != "bad_arguments"


def test_category_gave_up_early():
    calls = [tc("inspect_clash"), tc("try_fix", {"n": 1}, {"ok": False}), tc("submit_options")]
    assert ev.classify_failure(C, failed("no_verified_fix"), calls) == "gave_up_early"
    assert ev.classify_failure(C, failed("needs_clarification"), [tc("inspect_clash")]) == "gave_up_early"


def test_category_wrong_outcome():
    tries = [tc("try_fix", {"n": i}, {"ok": False}) for i in range(3)] + [tc("submit_options")]
    assert ev.classify_failure(C, failed("no_verified_fix"), tries) == "wrong_outcome"  # gave up after real tries
    assert ev.classify_failure(C, failed("fixed", ["must_not_edit"]), [tc("try_fix"), tc("submit_options")]) == "wrong_outcome"


def test_tool_error_code_maps_string_errors():
    assert ev.tool_error_code({"ok": True}) is None
    assert ev.tool_error_code({"error": {"code": "unknown_element"}}) == "unknown_element"
    assert ev.tool_error_code({"error": "no clash 'C9'; call list_clashes"}) == "unknown_clash"
    assert ev.tool_error_code({"error": "bad arguments for try_fix: x"}) == "bad_arguments"


# ---------------------------------------------------------------- summary aggregation and comparisons

def synth(cid, passed, latency_ms, cost, tokens=(1000, 100), steps=3, category=None, stop="submitted"):
    return {"id": cid, "passed": passed, "latency_ms": latency_ms, "cost_usd": cost, "cost_estimated": True,
            "input_tokens": tokens[0], "output_tokens": tokens[1], "steps": steps, "stop_reason": stop,
            "failure_category": category, "failed": [] if passed else ["verdict"]}


RESULTS = [synth("E01", True, 1000, 0.01), synth("E02", True, 2000, 0.02), synth("E03", False, 3000, 0.03, category="looped"),
           synth("E04", False, 10000, 0.04, steps=9, category="capped", stop="max_steps"),
           synth("E05", False, 4000, 0.05, category="looped")]


def test_summary_aggregates_cost_latency_and_categories():
    s = ev.summarize(RESULTS, wall_ms=9000)
    assert s["passed"] == 2 and s["cases"] == 5 and s["pass_rate"] == pytest.approx(0.4)
    assert s["mean_latency_ms"] == pytest.approx(4000) and s["median_latency_ms"] == 3000 and s["p95_latency_ms"] == 10000
    assert s["total_cost_usd"] == pytest.approx(0.15) and s["mean_cost_usd"] == pytest.approx(0.03)
    assert s["mean_tokens"] == pytest.approx(1100) and s["mean_steps"] == pytest.approx(4.2) and s["cost_estimated"]
    fb = s["failures_by_category"]
    assert fb["looped"] == ["E03", "E05"] and fb["capped"] == ["E04"] and fb["wrong_tool"] == []
    assert list(fb) == list(ev.FAILURE_CATEGORIES)
    assert s["stop_reasons"] == {"submitted": 4, "max_steps": 1}
    lines = "\n".join(ev.summary_lines(s) + ev.category_table(s))
    assert "p95 10.0 s" in lines and "total $0.1500" in lines and "| looped | 2 | E03, E05 |" in lines


def test_compare_and_mode_tables():
    old = {"stamp": "a", "mode": "graph", "cases": RESULTS, "summary": {"wall_ms": 1}}
    fixed = [dict(r, passed=True, failure_category=None) if r["id"] == "E03" else r for r in RESULTS]
    new = {"stamp": "b", "mode": "graph", "cases": fixed, "summary": {"wall_ms": 1}}
    table = "\n".join(ev.compare_table(ev.compare_reports(old, new)))
    assert "| Pass rate | 2/5 (40%) | 3/5 (60%) | +20 pts |" in table and "| looped | 2 | 1 (E05) | -1 |" in table
    modes = "\n".join(ev.mode_comparison({"graph": ev.summarize(RESULTS, 1), "raw": ev.summarize(fixed, 1)}))
    assert "| Metric | graph | raw |" in modes and "| looped | 2 | 1 |" in modes


def test_compare_cli_offline(tmp_path, capsys):
    old, new = tmp_path / "old.json", tmp_path / "new.json"
    old.write_text(json.dumps({"stamp": "a", "mode": "raw", "model": "claude", "cases": RESULTS, "summary": {}}))
    new.write_text(json.dumps({"stamp": "b", "mode": "raw", "model": "claude", "cases": RESULTS[:2], "summary": {}}))
    assert ev.main(["--compare", str(old), "--against", str(new)]) == 0
    out = capsys.readouterr().out
    assert "| Pass rate | 2/5 (40%) | 2/2 (100%) | +60 pts |" in out
    assert ev.main(["--against", str(new)]) == 2
