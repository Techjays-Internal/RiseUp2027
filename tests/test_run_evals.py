import json

import pytest

from support_resolver.agent.loop_raw import RunResult
from support_resolver.agent.outcome import derive_outcome
from support_resolver.config import Settings
from support_resolver.evals import run_evals as mod
from support_resolver.evals.run_evals import CaseResult, load_cases, run_evals
from support_resolver.tools import call_tool

MAYA = "maya.k@example.com"
TOTALS = {"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.01, "model_calls": 2,
          "tool_calls": 1, "latency_ms": 7}


def _case(cid, outcome):
    return {"id": cid, "category": "t", "difficulty": "easy", "split": "dev", "seed_overrides": {},
            "ticket": {"from": MAYA, "subject": "hi", "body": "hello"}, "simulated_approver": None,
            "expected": {"outcome": outcome, "db_changes": []}}


def _write(directory, *cases):
    directory.mkdir(exist_ok=True)
    for c in cases:
        (directory / f"{c['id']}.json").write_text(json.dumps(c))


def _settings(tmp_path):
    return Settings(base_url="http://x", api_key="k", model="m", runs_dir=tmp_path / "unused")


def _reply_agent(ticket, ctx, settings, tracer):
    call_tool("send_reply", json.dumps({"message": "Hello there", "kind": "info"}), ctx)
    return RunResult(run_id=tracer.run_id, outcome=derive_outcome(ctx.actions), stop_reason="final",
                     steps=1, reply="Hello there", actions=ctx.actions, totals=dict(TOTALS),
                     tools_called=["send_reply"])


def _fake_loops(monkeypatch, seen=None):
    """Make main's loop names run _reply_agent: swap run_case for one that records the agent it was
    given (the loop name) and runs the fake agent instead."""
    real = mod.run_case

    def fake_run_case(*args, agent, **kw):
        if seen is not None:
            seen.append(agent)
        return real(*args, agent=_reply_agent, **kw)

    monkeypatch.setattr(mod, "run_case", fake_run_case)


def _crash_first(ticket, ctx, settings, tracer):
    if ticket["subject"] == "boom":
        raise RuntimeError("kaput")
    return _reply_agent(ticket, ctx, settings, tracer)


def test_load_cases_sorted_and_filtered(tmp_path):
    _write(tmp_path / "c", _case("b-two", "replied_only"), _case("a-one", "replied_only"))
    assert [c["id"] for c in load_cases(tmp_path / "c")] == ["a-one", "b-two"]
    assert [c["id"] for c in load_cases(tmp_path / "c", only=["two"])] == ["b-two"]


def test_runner_pass_and_fail(tmp_path):
    cases = [_case("a", "replied_only"), _case("b", "refunded")]
    out = tmp_path / "evals" / "run1"
    results = run_evals(cases, _settings(tmp_path), agent=_reply_agent, out_dir=out)
    assert [r.passed for r in results] == [True, False]
    assert results[0].run_id == "run1-a"
    assert results[0].outcome == "replied_only"
    assert any("outcome" in f for f in results[1].failures)


def test_runner_survives_agent_crash(tmp_path):
    first = _case("a", "replied_only")
    first["ticket"]["subject"] = "boom"
    results = run_evals([first, _case("b", "replied_only")], _settings(tmp_path),
                        agent=_crash_first, out_dir=tmp_path / "o")
    assert results[0].passed is False
    assert results[0].outcome is None
    assert results[0].totals == {}
    assert results[0].failures == ["crashed: RuntimeError: kaput"]
    assert results[1].passed is True


def test_summary_written(tmp_path, monkeypatch, capsys):
    _write(tmp_path / "c", _case("a", "replied_only"), _case("b", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c")]) == 1
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["passed"] == 1 and summary["total"] == 2
    assert summary["cases"][0]["case_id"] == "a"
    assert summary["total_cost_usd"] == pytest.approx(0.02)
    assert summary["avg_cost_usd"] == pytest.approx(0.01)
    assert summary["failures_by_category"] == {"wrong_outcome": 1}
    assert "avg_seconds" in summary and "avg_model_calls" in summary
    text = capsys.readouterr().out
    assert "PASS  a  replied_only  2 calls" in text
    assert "Failures by category: wrong_outcome 1" in text
    assert "Avg per case: $0.0100" in text
    assert "Passed 1/2, total $0.0200" in text


def test_main_exit_code(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"), _case("b", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c")]) == 1
    assert mod.main(["--cases", str(tmp_path / "c"), "--only", "a"]) == 0


def test_case_result_dataclass():
    r = CaseResult("a", True, [], "refunded", "r-a", {})
    assert r.passed


def test_main_no_matching_cases_is_an_error(tmp_path, monkeypatch, capsys):
    _write(tmp_path / "c", _case("a", "replied_only"), _case("b", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c"), "--only", "nope"]) == 1
    assert "no cases" in capsys.readouterr().out.lower()
    assert mod.main(["--cases", str(tmp_path / "empty")]) == 1


def test_runner_survives_malformed_case(tmp_path):
    bad = _case("a", "replied_only")
    del bad["expected"]
    results = run_evals([bad, _case("b", "replied_only")], _settings(tmp_path),
                        agent=_reply_agent, out_dir=tmp_path / "o")
    assert results[0].passed is False
    assert results[0].failures[0].startswith("crashed: ")
    assert results[1].passed is True


@pytest.mark.parametrize("loop", ["langgraph", "raw"])
def test_main_passes_loop_name_to_run_case(tmp_path, monkeypatch, loop):
    # run_case only pauses and resumes for the name "langgraph", so main must not pass a callable
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    seen: list = []
    _fake_loops(monkeypatch, seen)
    assert mod.main(["--cases", str(tmp_path / "c"), "--loop", loop]) == 0
    assert seen == [loop]


def _flaky_agent():
    """Fails the case's first run (send_reply skipped), passes later ones."""
    flaky_runs = {"n": 0}

    def agent(ticket, ctx, settings, tracer):
        if ticket["subject"] == "flaky":
            flaky_runs["n"] += 1
        if ticket["subject"] == "flaky" and flaky_runs["n"] == 1:
            return RunResult(run_id=tracer.run_id, outcome=derive_outcome(ctx.actions), stop_reason="final",
                             steps=1, reply="", actions=ctx.actions, totals=dict(TOTALS), tools_called=[])
        return _reply_agent(ticket, ctx, settings, tracer)
    return agent


def test_runner_repeat_runs_in_rounds(tmp_path):
    cases = [_case("a", "replied_only"), _case("b", "replied_only")]
    out = tmp_path / "evals" / "run1"
    results = run_evals(cases, _settings(tmp_path), agent=_reply_agent, out_dir=out, repeat=2)
    assert [(r.case_id, r.attempt) for r in results] == [("a", 1), ("b", 1), ("a", 2), ("b", 2)]
    assert [r.run_id for r in results] == ["run1-a-r1", "run1-b-r1", "run1-a-r2", "run1-b-r2"]
    assert len({r.run_id for r in results}) == 4


def test_runner_default_run_id_unchanged(tmp_path):
    results = run_evals([_case("a", "replied_only")], _settings(tmp_path), agent=_reply_agent,
                        out_dir=tmp_path / "run1")
    assert results[0].run_id == "run1-a" and results[0].attempt == 1


def test_main_repeat_reports_pass_rates(tmp_path, monkeypatch, capsys):
    flaky = _case("f", "replied_only")
    flaky["ticket"]["subject"] = "flaky"
    _write(tmp_path / "c", _case("a", "replied_only"), flaky, _case("x", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    real, flaky_agent = mod.run_case, _flaky_agent()
    monkeypatch.setattr(mod, "run_case", lambda *a, agent: real(*a, agent=flaky_agent))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c"), "--repeat", "3"]) == 1
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["repeat"] == 3
    assert summary["total"] == 9 and summary["passed"] == 5
    assert summary["pass_rate"] == pytest.approx(5 / 9)
    assert summary["per_case"] == {"a": {"passed": 3, "runs": 3}, "f": {"passed": 2, "runs": 3},
                                   "x": {"passed": 0, "runs": 3}}
    assert summary["cases_passing_every_run"] == 1
    assert summary["avg_cost_usd"] == pytest.approx(0.01)
    text = capsys.readouterr().out
    assert "PASS  a  run 1  replied_only" in text
    assert "  3/3  a\n" in text
    assert "  2/3  f  flaky" in text
    assert "  0/3  x  always fails" in text
    assert "Cases that passed every run: 1/3" in text
    assert "Passed 5/9 runs (56%)" in text


def test_main_repeat_must_be_positive(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    with pytest.raises(SystemExit):
        mod.main(["--cases", str(tmp_path / "c"), "--repeat", "0"])
