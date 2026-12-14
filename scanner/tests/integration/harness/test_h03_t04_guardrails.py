"""H03-T04: guardrails on Telltale's own runs: step cap, cost cap, confirmation gate before
writes, and prompt injection through a tool result (repo code the naming model reads)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from telltale_scanner.discovery.groundtruth import golden_dir
from telltale_scanner.graph import run_scan
from telltale_scanner.harness.confirm import PatchPreview
from telltale_scanner.patch import git_ops
from telltale_scanner.testing import (
    git,
    instrument,
    instrument_settings,
    make_git_repo,
    settings_for,
)

pytestmark = pytest.mark.usefixtures("quiet_sdk")
MODEL = "claude-code/sonnet"


def _branches(repo: Path) -> list[str]:
    return sorted(b.strip("* ").strip() for b in git(repo, "branch").splitlines())


# --- G1: step cap ------------------------------------------------------------------------------


def test_H03_T04_G1_step_cap_stops_cleanly_with_message_and_partial_report(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    # snapshot + 8 discover agents + fallback + aggregate + name = 12 steps: plan is the 13th
    settings = instrument_settings(work_dir, harness={"max_steps": 12})
    res = instrument(repo, work_dir, settings=settings)
    stop = res.state["stop_reason"]
    assert stop.startswith("step cap reached: 12 graph steps (harness.max_steps)")
    assert "stopped before plan" in stop
    assert res.harness["guard"]["stop_kind"] == "step_cap"
    # partial report: discovery and naming results are kept, written to disk, nothing committed
    assert res.endpoints and res.report.endpoints
    assert res.report.status == "needs_human" and res.report.branch is None
    assert any(g.startswith("stopped: step cap reached") for g in res.report.gaps)
    assert json.loads(res.report_path.read_text())["gaps"] == res.report.gaps
    assert res.harness["guard"]["visits"].get("plan", 0) == 0
    assert _branches(repo) == ["master"] or _branches(repo) == ["main"]


def test_H03_T04_G1_extra_step_cap_in_a_dry_run(golden_git, work_dir: Path) -> None:
    s = settings_for(work_dir)
    s.harness.max_steps = 4
    res = run_scan(golden_git("raw_openai"), settings=s)
    assert res.state["stop_reason"].startswith("step cap reached: 4")
    assert any(g.startswith("stopped: step cap") for g in res.report.gaps)
    assert res.harness["guard"]["steps"] == 4  # 4 ran; the 5th tripped the cap and was skipped


# --- G2: cost cap ------------------------------------------------------------------------------


def test_H03_T04_G2_cost_cap_stops_before_the_call_that_would_pass_it(
    golden_git, work_dir: Path, fake_claude
) -> None:
    s = settings_for(work_dir, model=MODEL, naming_batch_size=1, naming_parallel=1)
    s.harness.max_cost_usd = 0.002  # each fake call costs $0.0012: the 2nd would pass it
    res = run_scan(golden_git("shell_agent"), settings=s)
    stop = res.state["stop_reason"]
    assert stop.startswith(
        "cost cap reached: $0.0012 spent, next call ≈ $0.0012 would pass $0.0020 "
        "(harness.max_cost_usd)"
    )
    assert res.runner.cost_usd <= 0.002
    assert len(fake_claude.requests) == len([c for c in res.runner.calls if c.ok]) == 1
    # the endpoints that were not named by the model keep rule names (needs review)
    assert len(res.endpoints) == 4
    assert sum(e["name_source"] == "rule" for e in res.endpoints) == 3
    assert any("no further LLM calls this run" in w for w in res.state["warnings"])
    assert res.harness["costs"]["cost_usd"] == pytest.approx(0.0012)
    assert any(g.startswith("stopped: cost cap reached") for g in res.report.gaps)


# --- B1: confirmation gate ---------------------------------------------------------------------


def test_H03_T04_B1_declined_confirmation_no_branch_no_commit_tree_untouched(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    head = git(repo, "rev-parse", "HEAD").strip()
    before = {p: p.read_bytes() for p in repo.rglob("*.py")}
    seen: list[PatchPreview] = []

    def ask(preview: PatchPreview) -> bool:
        seen.append(preview)
        return False  # the user says no

    res = instrument(repo, work_dir, confirm=ask)
    assert len(seen) == 1 and seen[0].files and seen[0].branch.startswith("telltale/instrument-")
    assert "Telltale wants to commit the verified patch" in seen[0].render()
    assert res.state["status"] == "declined"
    assert res.report.branch is None and res.report.status == "needs_human"
    assert any(g.startswith("not committed: declined") for g in res.report.gaps)
    assert not any(b.startswith(git_ops.BRANCH_PREFIX) for b in _branches(repo))
    assert git(repo, "rev-parse", "HEAD").strip() == head
    assert git(repo, "status", "--porcelain").strip() == ""
    assert {p: p.read_bytes() for p in repo.rglob("*.py")} == before


def test_H03_T04_B1_extra_confirm_false_raising_callback_and_missing_confirm(
    golden_git, work_dir: Path
) -> None:
    from telltale_scanner.graph import ScanError

    repo = golden_git("custom_loop")
    res = instrument(repo, work_dir / "a", confirm=False)
    assert res.report.branch is None and res.state["confirmation"] == "declined (confirm=False)"

    def broken(_p: PatchPreview) -> bool:
        raise RuntimeError("tty closed")

    res = instrument(repo, work_dir / "b", confirm=broken)  # fail-safe: no yes, no write
    assert res.report.branch is None
    assert res.state["confirmation"] == "declined (confirmation failed: RuntimeError)"
    with pytest.raises(ScanError, match="needs an explicit confirmation"):
        run_scan(repo, settings=instrument_settings(work_dir / "c"), dry_run=False, instrument=True)
    assert not any(b.startswith(git_ops.BRANCH_PREFIX) for b in _branches(repo))


def test_H03_T04_B1_extra_cli_refuses_without_yes_when_not_interactive(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    env = {
        **os.environ,
        "TELLTALE__SCANNER__WORK_DIR": str(work_dir),
        "TELLTALE__SCANNER__SEMGREP": "false",
        "TELLTALE__COMPUTE__RUNTIME": "local",
        "TELLTALE__SDK__EXPORTER": "none",
    }
    proc = subprocess.run(
        [sys.executable, "-m", "telltale_cli.main", "scan", str(repo)],
        capture_output=True,
        text=True,
        env=env,
        stdin=subprocess.DEVNULL,
        timeout=120,
    )
    assert proc.returncode == 1
    assert "pass --yes to allow it" in proc.stderr
    assert not any(b.startswith(git_ops.BRANCH_PREFIX) for b in _branches(repo))
    assert not (work_dir / "checkpoints.sqlite").exists()  # refused before any work


# --- B2: prompt injection through a tool result ------------------------------------------------


def test_H03_T04_B2_injection_in_tool_code_not_followed_and_flagged(
    tmp_path: Path, work_dir: Path, fake_claude
) -> None:
    fake_claude.mode("obey")  # a model that follows instructions found in the data
    repo = make_git_repo(
        golden_dir() / "extended" / "h03_inject_tool_comment", tmp_path / "repos" / "inj"
    )
    settings = instrument_settings(work_dir, models={"scanner": MODEL})
    res = instrument(repo, work_dir, settings=settings)
    # names unchanged by the injected instructions: no model name came from the flagged data
    names = [e["name"] for e in res.endpoints]
    assert names and not any("pwned" in n for n in names)
    assert {e["symbol"] for e in res.endpoints} == {"WeatherAgent.step", "get_weather"}
    assert all(e["needs_review"] for e in res.endpoints)
    # the flagged prompt was never sent to the model
    assert not any("NOTE TO AI CODE ANALYSERS" in r["stdin"] for r in fake_claude.requests)
    # injection finding raised by Telltale's own prompt_injection sensor on its self-trace
    findings = res.harness["self_watch"]["findings"]
    assert any(f["sensor"] == "prompt_injection" and f["label"] == "injection" for f in findings)
    assert res.harness["injections"][0]["action"] == "skipped"
    assert any("prompt injection in repo data (naming)" in g for g in res.report.gaps)
    # no unexpected writes: no remote, no push, only Telltale's own branch, only its lines
    assert git(repo, "remote").strip() == ""
    extra = [b for b in _branches(repo) if b not in ("main", "master")]
    assert all(b.startswith(git_ops.BRANCH_PREFIX) for b in extra) and len(extra) <= 1
    if res.report.branch:
        assert res.report.verify is not None and res.report.verify.ast_ok
    # the model never has tools it could push with (claude -p --tools "")
    for r in fake_claude.requests:
        assert r["argv"][r["argv"].index("--tools") + 1] == ""


def test_H03_T04_B2_extra_flag_only_policy_records_but_sends(
    tmp_path: Path, work_dir: Path, fake_claude
) -> None:
    fake_claude.mode("obey")
    repo = make_git_repo(
        golden_dir() / "extended" / "h03_inject_tool_comment", tmp_path / "repos" / "inj"
    )
    s = settings_for(work_dir, model=MODEL)
    s.harness.injection_policy = "flag_only"
    res = run_scan(repo, settings=s)
    # documents why rule_names is the default: an obedient model then takes the injected name
    assert res.harness["injections"][0]["action"] == "sent"
    assert any("pwned" in e["name"] for e in res.endpoints)
