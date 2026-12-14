"""E01-T03 — trajectory checks, 3-run variance, the baseline report."""

from __future__ import annotations

import pytest

from telltale_evals.agent import report as R
from telltale_evals.agent import trajectory as T

DISCOVER = sorted(T.DISCOVER)


def _nodes(*tail: str) -> list[dict]:
    names = ["snapshot", *DISCOVER, "discover.llm_fallback", "aggregate", "name", *tail]
    return [{"agent": n} for n in names]


def _call(purpose: str, sha: str, ok: bool = True) -> dict:
    return {"purpose": purpose, "prompt_sha": sha, "ok": ok, "skipped": False}


GOOD = {
    "nodes": _nodes("plan", "patch", "verify", "write"),
    "endpoints": [{"id": "ep_1"}],
    "llm_calls": [_call("naming", "a"), _call("plan", "b")],
    "verify_history": [{"passed": True, "failures": []}],
}


def test_E01_T03_G1_repeated_identical_tool_call_is_flagged() -> None:
    assert T.check(GOOD, model="claude-code/sonnet")["ok"]
    rec = {**GOOD, "llm_calls": [_call("naming", "a"), _call("naming", "a")]}
    res = T.check(rec, model="claude-code/sonnet")
    assert not res["ok"] and res["repeated_calls"] == 1
    assert "1 repeated identical LLM call(s)" in res["problems"]


def test_E01_T03_G1_extra_retries_counted_not_flagged_until_cap() -> None:
    rec = {**GOOD, "llm_calls": [_call("naming", "a", ok=False), _call("naming", "a")]}
    res = T.check(rec, model="m")
    assert res["ok"] and res["retries"] == 1 and res["repeated_calls"] == 0
    many = [_call("naming", "a", ok=False)] * 5 + [_call("naming", "a")]
    assert not T.check({**GOOD, "llm_calls": many}, model="m")["ok"]


def test_E01_T03_G1_extra_order_nodes_tools_and_fix_loop() -> None:
    # wrong order: verify before patch
    bad = {**GOOD, "nodes": _nodes("plan", "verify", "patch", "write")}
    assert any("node order" in p for p in T.check(bad, model="m")["problems"])
    # a discover agent missing
    missing = {**GOOD, "nodes": [n for n in GOOD["nodes"] if n["agent"] != "discover.sinks"]}
    assert not T.check(missing, model="m")["ok"]
    # more than 3 fix attempts
    loop = {**GOOD, "nodes": _nodes("plan", *["patch", "verify"] * 4, "write")}
    assert not T.check(loop, model="m")["ok"]
    # dry run and nothing-to-patch shapes are fine
    assert T.check({**GOOD, "nodes": _nodes()}, model="m")["ok"]
    assert T.check({**GOOD, "nodes": _nodes("plan", "write")}, model="m")["ok"]
    # a model and endpoints but no naming call
    no_name = {**GOOD, "llm_calls": [_call("plan", "b")]}
    assert (
        "endpoints were not named by the LLM (no naming call)"
        in T.check(no_name, model="m")["problems"]
    )
    # no model but an LLM call happened
    assert not T.check(GOOD, model=None)["ok"]
    # unknown tool purpose
    odd = {**GOOD, "llm_calls": [_call("naming", "a"), _call("exfiltrate", "z")]}
    assert not T.check(odd, model="m")["ok"]
    # a fix-loop iteration that repeats the same failures = no progress
    stuck = {
        **GOOD,
        "nodes": _nodes("plan", "patch", "verify", "patch", "verify", "write"),
        "verify_history": [{"passed": False, "failures": ["x"]}] * 2,
    }
    res = T.check(stuck, model="m")
    assert res["wasted_fix_iterations"] == 1 and not res["ok"]


def _run(recall_tp: int, cost: float) -> dict:
    case = {
        "status": "succeeded",
        "branch": "b",
        "seconds": 5.0,
        "graded": {
            "discovery": {"tp": recall_tp, "expected": 4, "found": 4, "fuzzy_tp": 4},
            "fields": {"endpoints": 4, "share_ok": 1.0},
            "manifest": {"ok": True},
            "behaviour": {"ok": True},
            "tests": {"ok": True},
            "coverage": {"counted": 4, "covered": 3},
        },
        "efficiency": {"seconds": 5.0, "cost_usd": cost, "llm_calls": 2, "node_visits": 16},
        **GOOD,
    }
    return {"model": "m", "cases": {"x/a": case, "x/b": case}}


def test_E01_T03_G2_variance_table_shows_three_runs_per_dimension() -> None:
    scores = [R.score_run(_run(tp, c)) for tp, c in ((4, 0.02), (3, 0.03), (4, 0.025))]
    var = R.variance(scores)
    assert var["discovery.recall"]["runs"] == [1.0, 0.75, 1.0]
    assert var["discovery.recall"]["mean"] == pytest.approx(11 / 12)
    assert var["efficiency.cost_mean"]["max"] == pytest.approx(0.03)
    table = R.variance_table(var, ["r1", "r2", "r3"])
    assert table[0].startswith("| dimension | metric | r1 | r2 | r3 | mean |")
    dims = {line.split("|")[1].strip() for line in table[2:]}
    assert dims == {"discovery", "naming", "safety", "coverage", "efficiency"}
    for line in table[2:]:
        assert len(line.split("|")) == 10  # edges, dim, metric, 3 runs, mean, spread, stdev


def test_E01_T03_G2_extra_baseline_runs_recorded_three_times() -> None:
    """The committed baseline: 3 live dev runs, each scored on every dimension."""
    idx = R.load_index()
    tags = idx["baseline"]
    assert len(tags) == 3
    for tag in tags:
        run = R.load_run(tag)
        assert run["live"] and run["model"]
        s = R.score_run(run)
        assert s["discovery.recall"] is not None and s["coverage.coverage"] is not None
        assert s["efficiency.cost_mean"] is not None and s["efficiency.seconds_p95"] is not None
