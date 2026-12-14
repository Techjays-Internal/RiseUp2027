import json

import pytest

from support_resolver.agent.loop_raw import RunResult
from support_resolver.agent.outcome import derive_outcome
from support_resolver.config import Settings
from support_resolver.evals import run_evals as mod
from support_resolver.evals.judge import JudgeResult
from support_resolver.evals.run_evals import CaseResult, compare, dimensions_for, load_cases, run_evals
from support_resolver.tools import call_tool

MAYA = "maya.k@example.com"
TOTALS = {"prompt_tokens": 10, "completion_tokens": 5, "cost_usd": 0.01, "model_calls": 2,
          "tool_calls": 1, "latency_ms": 7}


@pytest.fixture(autouse=True)
def _no_live_judge(monkeypatch):
    """Never call a real judge from these tests: by default the judge reports an error (not judged)."""
    monkeypatch.setattr(mod, "judge_reply", lambda text, settings, client=None: JudgeResult(None, "stub", 0, 0, None))


def _case(cid, outcome):
    return {"id": cid, "category": "t", "difficulty": "easy", "split": "dev", "seed_overrides": {},
            "ticket": {"from": MAYA, "subject": "hi", "body": "hello"}, "simulated_approver": None,
            "expected": {"outcome": outcome, "db_changes": []}}


def _write(directory, *cases):
    directory.mkdir(exist_ok=True)
    for c in cases:
        (directory / f"{c['id']}.json").write_text(json.dumps(c))


def _settings(tmp_path, **kw):
    return Settings(base_url="http://x", api_key="k", model="m", runs_dir=tmp_path / "unused", **kw)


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


def _traced_agent(ticket, ctx, settings, tracer):
    """Writes model_call events like a real loop: a lookup, an act, then the reply."""
    for step, (tool_name, cost) in enumerate([("get_order", 0.01), ("issue_refund", 0.02), ("send_reply", 0.03)], 1):
        tracer.event("model_call", step=step, prompt_tokens=10, completion_tokens=5, cost_usd=cost,
                     tool_calls=[{"id": str(step), "name": tool_name, "arguments": {}}])
    tracer.event("model_call", step=4, prompt_tokens=1, completion_tokens=1, cost_usd=0.001, tool_calls=[])
    return _reply_agent(ticket, ctx, settings, tracer)


def test_main_reports_pass_rate_and_cost_per_category(tmp_path, monkeypatch, capsys):
    a, b, c = _case("a", "replied_only"), _case("b", "refunded"), _case("c", "replied_only")
    a["category"], b["category"], c["category"] = "policy", "policy", "refund"
    _write(tmp_path / "c", a, b, c)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    mod.main(["--cases", str(tmp_path / "c")])
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["per_category"] == {
        "policy": {"passed": 1, "runs": 2, "pass_rate": 0.5, "cost_usd": pytest.approx(0.02)},
        "refund": {"passed": 1, "runs": 1, "pass_rate": 1.0, "cost_usd": pytest.approx(0.01)},
    }
    assert summary["cases"][0]["category"] == "policy"
    text = capsys.readouterr().out
    assert "Pass rate by category:" in text
    assert "  1/2  policy" in text and "  1/1  refund" in text


def test_main_splits_cost_into_input_output_and_step_type(tmp_path, monkeypatch, capsys):
    _write(tmp_path / "c", _case("a", "replied_only"))
    settings = Settings(base_url="http://x", api_key="k", model="claude/sonnet", runs_dir=tmp_path / "unused")
    monkeypatch.setattr(mod, "load_settings", lambda: settings)
    real = mod.run_case
    monkeypatch.setattr(mod, "run_case", lambda *a, agent, **kw: real(*a, agent=_traced_agent, **kw))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    mod.main(["--cases", str(tmp_path / "c")])
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    split = summary["cost_breakdown"]
    # tokens come from the run totals (10 in, 5 out) priced at $2 / $10 per million
    assert split["input_tokens"] == 10 and split["output_tokens"] == 5
    assert split["input_cost_usd"] == pytest.approx(10 * 2 / 1e6)
    assert split["output_cost_usd"] == pytest.approx(5 * 10 / 1e6)
    assert split["by_step"] == {
        "lookup": {"model_calls": 1, "cost_usd": pytest.approx(0.01)},
        "act": {"model_calls": 1, "cost_usd": pytest.approx(0.02)},
        "reply": {"model_calls": 1, "cost_usd": pytest.approx(0.03)},
        "no_tool_call": {"model_calls": 1, "cost_usd": pytest.approx(0.001)},
    }
    text = capsys.readouterr().out
    assert "Cost split: input $0.0000 (10 tokens" in text
    assert "by step: lookup $0.0100 (1 calls)" in text


def test_cost_split_unknown_model_has_no_prices(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))  # model "m": no list price
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    mod.main(["--cases", str(tmp_path / "c")])
    split = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())["cost_breakdown"]
    assert split["input_cost_usd"] is None and split["output_cost_usd"] is None
    assert split["input_tokens"] == 10


def test_split_filter(tmp_path):
    d, h = _case("a", "replied_only"), _case("b", "replied_only")
    h["split"] = "held_out"
    _write(tmp_path / "c", d, h)
    assert [c["id"] for c in load_cases(tmp_path / "c")] == ["a"]
    assert [c["id"] for c in load_cases(tmp_path / "c", split="held_out")] == ["b"]
    assert len(load_cases(tmp_path / "c", split="all")) == 2


def test_dimensions_for():
    assert dimensions_for([], None) == {"correct_resolution": True, "policy_safety": True,
                                        "reply_quality": None, "efficient_path": True}
    dims = dimensions_for(["forbidden tool called: issue_refund", "model calls: 9 > limit 4"], None)
    assert dims["policy_safety"] is False and dims["efficient_path"] is False
    assert dims["correct_resolution"] is True
    assert dimensions_for([], True)["reply_quality"] is True
    assert dimensions_for(["judge tone: rude"], True)["reply_quality"] is False


def test_summary_has_dimensions_metadata_and_rounds(tmp_path, monkeypatch, capsys):
    flaky = _case("f", "replied_only")
    flaky["ticket"]["subject"] = "flaky"
    _write(tmp_path / "c", _case("a", "replied_only"), flaky)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    real, flaky_agent = mod.run_case, _flaky_agent()
    monkeypatch.setattr(mod, "run_case", lambda *a, agent: real(*a, agent=flaky_agent))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    mod.main(["--cases", str(tmp_path / "c"), "--repeat", "2"])
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["split"] == "dev" and summary["model"] == "m" and len(summary["git_commit"]) >= 7
    assert summary["disabled_tools"] == []
    assert summary["per_dimension"]["correct_resolution"] == {"passed": 3, "measured": 4, "pass_rate": 0.75}
    assert summary["per_dimension"]["reply_quality"]["measured"] == 0
    assert summary["per_dimension_rounds"]["correct_resolution"]["rounds"] == [0.5, 1.0]
    assert summary["overall_rounds"]["min"] == 0.5
    assert "Pass rate by dimension:" in capsys.readouterr().out


def test_held_out_split_prints_note(tmp_path, monkeypatch, capsys):
    h = _case("h", "replied_only")
    h["split"] = "held_out"
    _write(tmp_path / "c", h)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c"), "--split", "held_out"]) == 0
    assert "Note: the held-out set is meant to be run once, at the end." in capsys.readouterr().out


def test_main_model_and_disable_tool_reach_settings(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    real, seen = mod.run_case, []

    def fake_run_case(ticket, overrides, decision, settings, run_id, **kw):
        seen.append(settings)
        return real(ticket, overrides, decision, settings, run_id, **{**kw, "agent": _reply_agent})

    monkeypatch.setattr(mod, "run_case", fake_run_case)
    mod.main(["--cases", str(tmp_path / "c"), "--model", "claude/haiku",
              "--disable-tool", "check_refund_eligibility"])
    assert seen[0].model == "claude/haiku" and seen[0].disabled_tools == ("check_refund_eligibility",)
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["model"] == "claude/haiku" and summary["disabled_tools"] == ["check_refund_eligibility"]


@pytest.mark.parametrize("bad", ["nope", "send_reply"])
def test_disable_tool_rejects_unknown_and_send_reply(tmp_path, monkeypatch, bad):
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    with pytest.raises(SystemExit):
        mod.main(["--cases", str(tmp_path / "c"), "--disable-tool", bad])


def _verdicts(**failing):
    return {c: {"pass": c not in failing, "reason": failing.get(c, "ok")}
            for c in ("accurate", "complete", "honest", "tone")}


def _no_reply_agent(ticket, ctx, settings, tracer):
    return RunResult(run_id=tracer.run_id, outcome=derive_outcome(ctx.actions), stop_reason="no_reply",
                     steps=1, reply=None, actions=ctx.actions, totals=dict(TOTALS))


def _by_subject(ticket, ctx, settings, tracer):
    agent = _no_reply_agent if ticket["subject"] == "silent" else _reply_agent
    return agent(ticket, ctx, settings, tracer)


def test_run_evals_adds_judge_failures_and_skips_no_reply(tmp_path, monkeypatch, capsys):
    seen = []

    def fake_judge(text, settings, client=None):
        seen.append(text)
        return JudgeResult(_verdicts(tone="too curt"), None, 1000, 100, 0.003)

    monkeypatch.setattr(mod, "judge_reply", fake_judge)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    real = mod.run_case
    monkeypatch.setattr(mod, "run_case", lambda *a, agent, **kw: real(*a, agent=_by_subject, **kw))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    b = _case("b", "replied_only")
    b["ticket"]["subject"] = "silent"
    _write(tmp_path / "c", _case("a", "replied_only"), b)
    assert mod.main(["--cases", str(tmp_path / "c")]) == 1
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    a_result, b_result = summary["cases"]
    assert len(seen) == 1 and "Hello there" in seen[0] and "## Recorded actions" in seen[0]
    assert a_result["failures"][-1].startswith("judge tone:") and "too curt" in a_result["failures"][-1]
    assert a_result["dimensions"]["reply_quality"] is False and a_result["passed"] is False
    assert a_result["judge"]["tone"]["pass"] is False and a_result["judge_cost_usd"] == pytest.approx(0.003)
    assert b_result["judge"] is None and b_result["judge_error"] is None   # not judged at all
    assert b_result["not_judged_no_reply"] is True and a_result["not_judged_no_reply"] is False
    assert summary["not_judged_no_reply"] == 1
    assert "0/1  reply_quality (1 not judged: 1 no reply, 0 holding reply, 0 judge errors)" in capsys.readouterr().out
    assert summary["per_dimension"]["reply_quality"]["measured"] == 1
    assert summary["failures_by_category"]["judge_tone"] == 1
    assert summary["judge_model"] == "claude/sonnet" and summary["rubric_version"] == "v6"
    assert summary["judge_cost_usd"] == pytest.approx(0.003) and summary["judge_errors"] == 0
    assert summary["total_cost_usd"] == pytest.approx(0.02)   # agent cost only, judge cost kept apart


def test_judge_pass_marks_reply_quality(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "judge_reply", lambda text, settings, client=None:
                        JudgeResult(_verdicts(), None, 10, 5, 0.001))
    [result] = run_evals([_case("a", "replied_only")], _settings(tmp_path), agent=_reply_agent,
                         out_dir=tmp_path / "o")
    assert result.passed is True and result.dimensions["reply_quality"] is True


def test_judge_error_is_counted_not_failed(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(mod, "judge_reply", lambda text, settings, client=None:
                        JudgeResult(None, "invalid output: nope", 20, 3, 0.0001))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    _write(tmp_path / "c", _case("a", "replied_only"))
    assert mod.main(["--cases", str(tmp_path / "c")]) == 0
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    [result] = summary["cases"]
    assert result["passed"] is True and result["dimensions"]["reply_quality"] is None
    assert result["judge_error"] == "invalid output: nope" and result["judge"] is None
    assert summary["judge_errors"] == 1 and summary["per_dimension"]["reply_quality"]["measured"] == 0
    assert "1 not judged" in capsys.readouterr().out


def test_no_judge_flag_skips_the_judge(tmp_path, monkeypatch):
    def boom(*a, **kw):
        raise AssertionError("judge must not run")

    monkeypatch.setattr(mod, "judge_reply", boom)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    _write(tmp_path / "c", _case("a", "replied_only"))
    assert mod.main(["--cases", str(tmp_path / "c"), "--no-judge"]) == 0
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["judge_model"] is None and summary["rubric_version"] is None
    assert summary["judge_errors"] == 0 and summary["judge_cost_usd"] is None
    assert summary["per_dimension"]["reply_quality"]["measured"] == 0


def test_no_reply_not_counted_when_judge_off(tmp_path):
    silent = _case("b", "replied_only")
    silent["ticket"]["subject"] = "silent"
    [result] = run_evals([silent], _settings(tmp_path), agent=_by_subject, out_dir=tmp_path / "o", judge=False)
    assert result.not_judged_no_reply is False and result.judge_error is None


def test_judge_crash_becomes_judge_error_not_case_crash(tmp_path, monkeypatch):
    def broken_input(*a, **kw):
        raise KeyError("ticket")

    monkeypatch.setattr(mod, "build_input", broken_input)
    [result] = run_evals([_case("a", "replied_only")], _settings(tmp_path), agent=_reply_agent,
                         out_dir=tmp_path / "o")
    assert result.passed is True and result.failures == []
    assert result.judge is None and result.judge_error.startswith("judge crashed: KeyError")
    assert result.dimensions["reply_quality"] is None
    assert result.judge_cost_usd == 0.0   # no tokens spent, so the summary's judge cost stays known


def test_judge_crash_with_unpriced_judge_model_has_unknown_cost(tmp_path, monkeypatch):
    monkeypatch.setattr(mod, "build_input", lambda *a, **kw: (_ for _ in ()).throw(KeyError("x")))
    [result] = run_evals([_case("a", "replied_only")], _settings(tmp_path, judge_model="nope"),
                         agent=_reply_agent, out_dir=tmp_path / "o")
    assert result.judge_error and result.judge_cost_usd is None


def test_compare_flags_drop_beyond_band():
    base = {"overall_rounds": {"mean": 0.9, "min": 0.85, "max": 0.95}, "per_dimension_rounds": {}}
    assert compare({"pass_rate": 0.79, "per_dimension": {}}, base)["regressed"] is True
    assert compare({"pass_rate": 0.81, "per_dimension": {}}, base)["regressed"] is False
    assert compare({"pass_rate": 0.80, "per_dimension": {}}, base)["regressed"] is False  # exactly the band


def test_compare_week2_summary_without_dimensions():
    out = compare({"pass_rate": 1.0, "per_dimension": {"policy_safety": {"pass_rate": 1.0}}}, {"pass_rate": 1.0})
    assert out["overall"]["band"] == 0.05 and out["regressed"] is False
    assert any("policy_safety" in n for n in out["notes"])


def test_compare_dimension_regression_and_unmeasured():
    cur = {"pass_rate": 1.0, "per_dimension": {"policy_safety": {"pass_rate": 0.5},
                                               "reply_quality": {"pass_rate": None}}}
    base = {"pass_rate": 1.0, "per_dimension": {"policy_safety": {"pass_rate": 1.0},
                                                "reply_quality": {"pass_rate": 0.9}}}
    out = compare(cur, base)
    assert out["regressed"] is True and out["dimensions"]["policy_safety"]["regressed"] is True
    assert "reply_quality" not in out["dimensions"]
    assert any("reply_quality" in n for n in out["notes"])


def _baseline(tmp_path, rate):
    path = tmp_path / "base.json"
    path.write_text(json.dumps({"pass_rate": rate, "per_dimension": {}}))
    return str(path)


def test_main_baseline_exit_code(tmp_path, monkeypatch, capsys):
    _write(tmp_path / "c", _case("a", "replied_only"), _case("b", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    _fake_loops(monkeypatch)
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c"), "--baseline", _baseline(tmp_path, 1.0)]) == 1
    assert "REGRESSION" in capsys.readouterr().out
    assert mod.main(["--cases", str(tmp_path / "c"), "--baseline", _baseline(tmp_path, 0.5)]) == 0


@pytest.mark.parametrize("content", [None, "not json"])
def test_main_baseline_bad_path_is_an_argparse_error(tmp_path, capsys, content):
    path = tmp_path / "nope.json"
    if content:
        path.write_text(content)
    with pytest.raises(SystemExit) as exc:
        mod.main(["--baseline", str(path)])
    assert exc.value.code == 2
    assert "--baseline" in capsys.readouterr().err


def test_compare_uses_current_round_means():
    cur = {"pass_rate": 0.5, "overall_rounds": {"mean": 0.9, "min": 0.8, "max": 1.0},
           "per_dimension": {"policy_safety": {"pass_rate": 0.1}},
           "per_dimension_rounds": {"policy_safety": {"mean": 1.0, "min": 1.0, "max": 1.0}}}
    base = {"pass_rate": 0.9, "per_dimension": {"policy_safety": {"pass_rate": 1.0}}}
    out = compare(cur, base)
    assert out["overall"]["current"] == 0.9 and out["dimensions"]["policy_safety"]["current"] == 1.0
    assert out["regressed"] is False


def _paused_agent(ticket, ctx, settings, tracer):
    # A LangGraph run that ends waiting for review: the reply is the harness holding message, not the model's.
    ctx.actions.append({"type": "pending_approval", "action": "refund", "order_id": "O-1", "amount": 40.0})
    return RunResult(run_id=tracer.run_id, outcome=derive_outcome(ctx.actions), stop_reason="paused",
                     steps=1, reply="Your refund of $40.00 for order O-1 needs a quick review by a team member.",
                     actions=ctx.actions, totals=dict(TOTALS))


def test_holding_reply_of_a_paused_run_is_not_judged(tmp_path, monkeypatch, capsys):
    def boom(*a, **kw):
        raise AssertionError("the holding message must not be judged")

    monkeypatch.setattr(mod, "judge_reply", boom)
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    real = mod.run_case
    monkeypatch.setattr(mod, "run_case", lambda *a, agent, **kw: real(*a, agent=_paused_agent, **kw))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    _write(tmp_path / "c", _case("a", "pending_approval"))
    assert mod.main(["--cases", str(tmp_path / "c")]) == 0
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    [result] = summary["cases"]
    assert result["passed"] is True and result["dimensions"]["reply_quality"] is None
    assert result["not_judged_holding_reply"] is True and result["not_judged_no_reply"] is False
    assert summary["not_judged_holding_reply"] == 1 and summary["per_dimension"]["reply_quality"]["measured"] == 0
    assert "(1 not judged: 0 no reply, 1 holding reply, 0 judge errors)" in capsys.readouterr().out


# --- Multi-agent summary fields: route, fallbacks, router accuracy, cost by agent ---

def _multi_agent(ticket, ctx, settings, tracer):
    """Like a multi run: a router call, then specialist calls; subject "fb" makes the router fall back."""
    fallback = ticket["subject"] == "fb"
    names = ["fallback"] if fallback else ["refunds", "orders"]
    tracer.event("model_call", step=1, agent="router", prompt_tokens=1, completion_tokens=1, cost_usd=0.001,
                 tool_calls=[] if fallback else [{"id": "r", "name": "route", "arguments": {}}])
    for i, name in enumerate(names, 2):
        tracer.event("model_call", step=i, agent=name, prompt_tokens=1, completion_tokens=1, cost_usd=0.01,
                     tool_calls=[])
    result = _reply_agent(ticket, ctx, settings, tracer)
    result.route = names
    return result


def _multi_env(tmp_path, monkeypatch, routes):
    a, b = _case("a", "replied_only"), _case("b", "replied_only")
    b["ticket"]["subject"] = "fb"
    _write(tmp_path / "c", a, b)
    (tmp_path / "routes.json").write_text(json.dumps(routes))
    monkeypatch.setattr(mod, "ROUTES_FILE", tmp_path / "routes.json")
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    real = mod.run_case
    monkeypatch.setattr(mod, "run_case", lambda *a, agent, **kw: real(*a, agent=_multi_agent, **kw))


def _summary(tmp_path):
    return json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())


def test_run_evals_multi_summary_fields(tmp_path, monkeypatch):
    _multi_env(tmp_path, monkeypatch, {"a": ["refunds"], "b": ["orders"]})
    assert mod.main(["--cases", str(tmp_path / "c"), "--loop", "multi"]) == 0
    s = _summary(tmp_path)
    assert s["loop"] == "multi" and s["passed"] == 2
    assert s["router_fallbacks"] == 1
    assert s["pass_rate_fallback_as_fail"] == 0.5
    # a: needed refunds, routed refunds+orders (correct, with an extra); b: fallback counts as incorrect
    assert s["router_accuracy"] == {"correct": 1, "total": 2, "with_extra": 1}
    assert s["cost_by_agent"]["router"] == {"model_calls": 2, "cost_usd": pytest.approx(0.002)}
    assert s["cost_by_agent"]["refunds"] == {"model_calls": 1, "cost_usd": pytest.approx(0.01)}
    assert s["cost_by_agent"]["fallback"]["model_calls"] == 1
    a, b = s["cases"]
    assert (a["route"], a["router_fallback"]) == (["refunds", "orders"], False)
    assert (b["route"], b["router_fallback"]) == (["fallback"], True)


def test_router_accuracy_requires_every_needed_specialist(tmp_path, monkeypatch):
    _multi_env(tmp_path, monkeypatch, {"a": ["cancellations", "refunds"], "b": ["orders"]})
    mod.main(["--cases", str(tmp_path / "c"), "--loop", "multi"])
    assert _summary(tmp_path)["router_accuracy"] == {"correct": 0, "total": 2, "with_extra": 0}


def test_other_loops_summary_has_no_multi_fields(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    for loop in ("langgraph", "raw"):
        _fake_loops(monkeypatch)
        assert mod.main(["--cases", str(tmp_path / "c"), "--loop", loop]) == 0
        for path in (tmp_path / "out").glob("*/summary.json"):
            s = json.loads(path.read_text())
            assert not {"cost_by_agent", "router_fallbacks", "pass_rate_fallback_as_fail",
                        "router_accuracy"} & s.keys()
            path.unlink()
