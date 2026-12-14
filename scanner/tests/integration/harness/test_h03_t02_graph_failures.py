"""H03-T02 (graph level): a killed tool process or malformed data inside a node becomes a
typed, clean failure with a reason; an empty discovery result is a clean "nothing to do"."""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

import pytest

from telltale_scanner.patch import git_ops
from telltale_scanner.testing import git, instrument

pytestmark = pytest.mark.usefixtures("quiet_sdk")


def _branches(repo: Path) -> list[str]:
    return [b.strip("* ").strip() for b in git(repo, "branch").splitlines()]


def test_H03_T02_B1_killed_tool_in_patch_node_ends_with_clean_failure(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    head = git(repo, "rev-parse", "HEAD").strip()

    def killed(_dir: Path, _attempt: int) -> None:  # e.g. git or a formatter killed by SIGKILL
        raise subprocess.CalledProcessError(-9, ["git", "apply"])

    t0 = time.monotonic()
    res = instrument(repo, work_dir, patch_hook=killed)
    assert time.monotonic() - t0 < 60  # no hang
    assert res.report.status == "failed"
    reason = next(w for w in res.state["warnings"] if w.startswith("patch failed"))
    assert "CalledProcessError" in reason and "SIGKILL" in reason
    assert res.report.branch is None and not any(
        b.startswith(git_ops.BRANCH_PREFIX) for b in _branches(repo)
    )
    assert git(repo, "rev-parse", "HEAD").strip() == head
    assert git(repo, "status", "--porcelain").strip() == ""
    # the graph went patch → write (verify skipped), and write recorded nothing committed
    assert res.harness["guard"]["visits"].get("verify", 0) == 0
    assert res.harness["guard"]["visits"]["write"] == 1


def test_H03_T02_B1_extra_killed_tests_in_verify_node_clean_failure(
    golden_git, work_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import telltale_scanner.graph as graph

    def killed_tests(*_a, **_kw):
        raise subprocess.CalledProcessError(-9, ["pytest"])

    monkeypatch.setattr(graph, "run_tests", killed_tests)
    repo = golden_git("custom_loop")
    res = instrument(repo, work_dir)
    assert res.report.status == "failed"
    assert any(w.startswith("verify failed: CalledProcessError") for w in res.state["warnings"])
    assert res.report.branch is None


def test_H03_T02_B3_no_endpoints_is_a_clean_nothing_to_do(golden_git, work_dir: Path) -> None:
    repo = golden_git("no_llm")
    res = instrument(repo, work_dir)
    assert res.report.status == "no_change"
    assert res.endpoints == []
    assert "nothing to do: no endpoints found" in res.state["warnings"]
    assert res.report.branch is None
    assert res.harness["guard"]["visits"].get("patch", 0) == 0
