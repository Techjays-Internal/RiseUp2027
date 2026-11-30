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
    _write(tmp_path / "c", _case("a", "replied_only"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "AGENTS", {"langgraph": _reply_agent, "raw": _reply_agent})
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c")]) == 0
    summary = json.loads(next((tmp_path / "out").glob("*/summary.json")).read_text())
    assert summary["passed"] == 1 and summary["total"] == 1
    assert summary["cases"][0]["case_id"] == "a"
    assert summary["total_cost_usd"] == pytest.approx(0.01)
    text = capsys.readouterr().out
    assert "PASS  a  replied_only  2 calls" in text
    assert "Passed 1/1, total $0.0100" in text


def test_main_exit_code(tmp_path, monkeypatch):
    _write(tmp_path / "c", _case("a", "replied_only"), _case("b", "refunded"))
    monkeypatch.setattr(mod, "load_settings", lambda: _settings(tmp_path))
    monkeypatch.setattr(mod, "AGENTS", {"langgraph": _reply_agent, "raw": _reply_agent})
    monkeypatch.setattr(mod, "EVALS_OUT", tmp_path / "out")
    assert mod.main(["--cases", str(tmp_path / "c")]) == 1
    assert mod.main(["--cases", str(tmp_path / "c"), "--only", "a"]) == 0


def test_case_result_dataclass():
    r = CaseResult("a", True, [], "refunded", "r-a", {})
    assert r.passed


def test_main_no_matching_cases_is_an_error(tmp_path, monkeypatch, capsys):
    _write(tmp_path / "c", _case("a", "replied_only"))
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
