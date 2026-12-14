"""H03-T03: context budget for the fix loop, and the loop guard inside Telltale's own loop
(in-code guard + Telltale's own loop_detector on its self-trace, dogfooding)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_scanner.harness.context import estimate_tokens, fit_history
from telltale_scanner.testing import git, instrument, instrument_settings

pytestmark = pytest.mark.usefixtures("quiet_sdk")


def _attempt(n: int, failures: int = 6, size: int = 900) -> dict:
    fails = [
        f'smoke: entry raised: Traceback (most recent call last):\n  File "/tmp/w/patches/'
        f"sc_1/attempt-{n}/app/m{i}.py\", line {i}, in f\nKeyError: 'k{i}' " + "x" * size
        for i in range(failures)
    ]
    return {"attempt": n, "report": {"passed": False, "failures": fails}, "changed_files": []}


def test_H03_T03_G1_long_fix_loop_history_stays_under_budget_old_steps_summarised() -> None:
    history = [_attempt(n) for n in range(1, 9)]  # a long loop: 8 attempts, big failures
    raw = estimate_tokens(json.dumps(history))
    block = fit_history(history, keep_last=2, token_budget=1500)
    assert raw > 5 * 1500  # the untruncated history would blow the budget
    assert block["tokens"] <= 1500
    assert [a["attempt"] for a in block["recent"]] == [7, 8]  # last N kept in full
    assert len(block["older_summary"]) + block["omitted"] == 6  # older ones summarised
    assert all(s.startswith("attempt ") for s in block["older_summary"])
    for a in block["recent"]:  # actionable lines, no tracebacks or work paths
        assert all("Traceback" not in f and "/patches/" not in f for f in a["failures"])
    tight = fit_history(history, keep_last=2, token_budget=300)
    assert tight["tokens"] <= 300 or (len(tight["recent"]) == 1 and not tight["older_summary"])


def _tamper(patched: Path, attempt: int) -> None:
    """The same non-Telltale change on every attempt: the fix loop cannot make progress."""
    f = patched / "taskrunner/notes.py"
    f.write_text(
        f.read_text(encoding="utf-8").replace('f"{name}.md"', 'f"{name}.txt"'), encoding="utf-8"
    )


def test_H03_T03_B1_repeating_patch_stopped_by_loop_guard_and_self_loop_detector(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    settings = instrument_settings(work_dir, harness={"fix_attempts": 6})
    res = instrument(repo, work_dir, patch_hook=_tamper, settings=settings)
    stop = res.state["stop_reason"]
    assert stop.startswith("loop detected") and "loop_detector" in stop
    assert res.report.status == "needs_human" and res.report.branch is None
    assert any(g.startswith("stopped: loop detected") for g in res.report.gaps)
    guard = res.harness["guard"]
    assert guard["visits"]["patch"] == 3 < 6  # stopped well before the attempt cap
    assert guard["visits"]["verify"] == 3  # the attempt in flight is verified, then the stop
    # the self-trace shows Telltale's own loop_detector finding
    findings = res.harness["self_watch"]["findings"]
    assert any(f["sensor"] == "loop_detector" and f["label"] == "loop.repeat" for f in findings)
    lines = [json.loads(x) for x in res.selftrace_path.read_text().splitlines()]
    assert any(d.get("reading", {}).get("label") == "loop.repeat" for d in lines)
    # the fix-loop history went into the prompt within its budget (T03-G1 at graph level)
    hist = [
        a.reason
        for r in res.report.agent_reports
        if r.agent == "patch"
        for a in r.actions
        if a.action == "history"
    ]
    assert hist and all("budget 1500" in h for h in hist)
    assert git(repo, "status", "--porcelain").strip() == ""


def test_H03_T03_B1_extra_in_code_guard_when_self_sensors_off(golden_git, work_dir: Path) -> None:
    repo = golden_git("custom_loop")
    settings = instrument_settings(work_dir, harness={"fix_attempts": 6, "self_sensors": False})
    res = instrument(repo, work_dir, patch_hook=_tamper, settings=settings)
    stop = res.state["stop_reason"]
    assert stop.startswith("loop detected: attempts 2–3") and "no progress" in stop
    assert res.harness["guard"]["stop_kind"] == "loop_detected"
    assert res.report.branch is None
