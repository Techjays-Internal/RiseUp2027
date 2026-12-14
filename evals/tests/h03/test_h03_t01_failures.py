"""H03-T01: failure analysis of Telltale's own agent: every failure has exactly one category,
the counts add up, and a forced LLM timeout is recorded (not lost)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from telltale_evals import h03_golden as h
from telltale_scanner.harness.failures import CATEGORIES, Failure, classify, counts
from telltale_scanner.naming.budget import CallRecord

pytestmark = pytest.mark.usefixtures("quiet_sdk")
MODEL = "claude-code/sonnet"
GOLDEN = h.GOLDEN


def _fake_result(**kw) -> SimpleNamespace:
    """A ScanResult-shaped object with one failure of every kind."""
    calls = [
        CallRecord("naming", ok=True, node="name", retries=2),  # 2 retried errors, recovered
        CallRecord("naming", ok=False, node="name", error_type="LLMSchemaError", error="bad"),
        CallRecord("naming", ok=True, node="name", repair=True),  # the repair worked
        CallRecord("plan", ok=False, node="plan", error_type="LLMTimeout", error="timed out"),
    ]
    return SimpleNamespace(
        runner=SimpleNamespace(calls=calls, warnings=["LLM budget $0.50 reached; rest"]),
        endpoints=[
            {"file": "a.py", "symbol": "f", "kind": "llm", "name_reason": "llm"},
            {
                "file": "b.py",
                "symbol": "g",
                "kind": "tool",
                "name_reason": "rule (invalid or low-confidence model output)",
            },
        ],
        state={
            "plan": {},
            "warnings": ["patch failed: CalledProcessError: died"],
            "verify_history": [
                {"report": {"passed": False, "failures": ["AST: x"]}},
                {"report": {"passed": True, "failures": []}},
            ],
            "stop_reason": "loop detected: attempts 2–3 …",
        },
        harness={"guard": {"stop_kind": "loop_detected"}},
        **kw,
    )


def test_H03_T01_G1_every_failure_has_exactly_one_category_counts_add_up() -> None:
    gt = {
        "endpoints": [
            {"file": "a.py", "symbol": "f", "kind": "llm"},
            {"file": "b.py", "symbol": "g", "kind": "tool"},
            {"file": "c.py", "symbol": "missed", "kind": "tool"},
        ]
    }
    failures = classify(_fake_result(), gt)
    assert all(isinstance(f, Failure) and f.category in CATEGORIES for f in failures)
    c = counts(failures)
    assert sum(c.values()) == len(failures)  # one category each: the counts add up
    assert c == {
        "wrong_path": 0,
        "needs_entry": 0,
        "invalid_name": 1,
        "discovery_miss": 1,
        "patch_failed": 1,
        "verify_failed": 1,
        "llm_timeout_error": 3,  # 2 retried (recovered) + 1 timeout
        "malformed_output": 1,
        "budget_hit": 1,
        "looped": 1,
        "empty_result": 0,
    }
    rec = {f.category: f.recovered for f in failures if f.category in ("malformed_output",)}
    assert rec["malformed_output"] is True  # repaired by the re-ask
    verify = next(f for f in failures if f.category == "verify_failed")
    assert verify.recovered is True  # a later attempt passed
    assert sum(counts(failures, unrecovered_only=True).values()) == len(failures) - 4


def test_H03_T01_G1_extra_run_log_categories_add_up_on_real_runs(
    tmp_path: Path, fake_claude
) -> None:
    fake_claude.mode("invalid")  # malformed replies: repair, then rule fallback
    runs = h.run_batch(
        "after",
        model=MODEL,
        groups=("golden",),
        only=["raw_openai", "custom_loop"],
        data=tmp_path / "data",
        log=lambda _m: None,
    )
    assert set(runs) == {"golden/raw_openai", "golden/custom_loop"}
    s = h.summarize(runs)
    assert (
        sum(s["by_category"].values())
        == s["failures"]
        == sum(len(r["failures"]) for r in runs.values())
    )
    assert s["by_category"]["malformed_output"] >= 2
    for r in runs.values():
        assert all(f["category"] in CATEGORIES for f in r["failures"])
    # cached: a second batch does not rerun (no new model requests)
    n = len(fake_claude.requests)
    h.run_batch(
        "after",
        model=MODEL,
        groups=("golden",),
        only=["raw_openai"],
        data=tmp_path / "data",
        log=lambda _m: None,
    )
    assert len(fake_claude.requests) == n


def test_H03_T01_B1_forced_llm_timeout_recorded_under_llm_timeout(
    tmp_path: Path, fake_claude, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_claude.mode("sleep")  # the CLI hangs: every call times out
    monkeypatch.setenv("TELLTALE__SCANNER__LLM_TIMEOUT_S", "0.5")
    monkeypatch.setenv("TELLTALE__HARNESS__RETRY_ATTEMPTS", "1")
    monkeypatch.setenv("TELLTALE__HARNESS__RETRY_BASE_S", "0.01")
    rec = h.run_one(
        "golden",
        "raw_openai",
        GOLDEN / "raw_openai",
        model=MODEL,
        profile="after",
        tmp=tmp_path,
    )
    timeouts = [f for f in rec["failures"] if f["category"] == "llm_timeout_error"]
    assert timeouts and any("LLMTimeout" in f["detail"] for f in timeouts)
    assert rec["status"] in ("succeeded", "failed", "needs_human", "no_change")  # not lost
    assert not any(f["category"] == "malformed_output" for f in rec["failures"])


def test_H03_T01_extra_crashed_run_is_a_data_point(tmp_path: Path) -> None:
    def boom(*_a, **_kw):
        raise RuntimeError("graph crashed")

    rec = h.run_one(
        "golden",
        "raw_openai",
        GOLDEN / "raw_openai",
        model=None,
        profile="after",
        tmp=tmp_path,
        scan=boom,
    )
    assert rec["status"] == "error"
    assert [f["category"] for f in rec["failures"]] == ["wrong_path"]


def test_H03_T01_extra_ledger_stops_before_the_cap(tmp_path: Path) -> None:
    led = h.Ledger(tmp_path / "spend.jsonl", 0.10)
    led.record("x", 0.08, MODEL)
    assert led.check(0.01) == pytest.approx(0.02)
    with pytest.raises(h.BudgetExceeded):
        led.check(0.05)


def test_H03_T01_extra_before_profile_turns_the_guards_off(tmp_path: Path) -> None:
    b = h.settings_for(tmp_path, MODEL, "before").harness
    a = h.settings_for(tmp_path, MODEL, "after").harness
    assert (b.retry_attempts, b.repair_retries, b.self_sensors) == (0, 0, False)
    assert b.injection_policy == "flag_only" and b.max_cost_usd >= 1000
    assert (a.retry_attempts, a.repair_retries, a.max_steps, a.max_cost_usd) == (3, 1, 60, 1.0)
    assert len([r for r in h.run_set(("golden",))]) == 25
    # The 4 demo targets: sdlc-pipeline is in the repo; the 3 third-party sources are fetched on
    # demand (scripts/fetch_targets.py). Every fetched target must be in the run set, and with all
    # sources fetched that is all 4.
    targets_dir = Path(__file__).resolve().parents[3] / "fixtures" / "targets"
    fetched = sorted(d.parent.name for d in targets_dir.glob("*/src") if d.is_dir())
    names = sorted(r[1] for r in h.run_set(("targets",)))
    assert names == [n for n in fetched if n in names] and "sdlc-pipeline" in names
    assert len(names) == len(fetched)
    if len(fetched) == 4:
        assert len(names) == 4
