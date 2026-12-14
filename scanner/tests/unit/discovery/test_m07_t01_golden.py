"""M07-T01: golden repos and their ground truth."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from telltale_scanner.discovery.groundtruth import (
    GroundTruthError,
    golden_repos,
    load_ground_truth,
)

EXPECTED_REPOS = {
    "raw_openai",
    "raw_anthropic",
    "langgraph_support",
    "litellm_agent",
    "custom_loop",
    "multi_agent_handoff",
    "mcp_agent",
    "shell_agent",
    "hardcoded_key",
    "no_llm",
}


def test_ten_golden_repos_exist() -> None:
    assert {p.name for p in golden_repos()} == EXPECTED_REPOS


@pytest.mark.parametrize("repo", sorted(EXPECTED_REPOS))
def test_M07_T01_G1_golden_repo_tests_pass(repo: str) -> None:
    root = next(p for p in golden_repos() if p.name == repo)
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="],
        cwd=root,
        capture_output=True,
        text=True,
        env=env,
        timeout=120,
    )
    assert proc.returncode == 0, proc.stdout[-2000:] + proc.stderr[-2000:]
    assert " passed" in proc.stdout


@pytest.mark.parametrize("repo", sorted(EXPECTED_REPOS))
def test_every_ground_truth_validates(repo: str) -> None:
    gt = load_ground_truth(next(p for p in golden_repos() if p.name == repo))
    assert gt["repo"]
    if repo == "no_llm":
        assert gt["endpoints"] == [] and gt["frameworks"] == []
    else:
        assert gt["endpoints"]


def test_M07_T01_B1_validator_rejects_missing_symbol(tmp_path: Path) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "agent.py").write_text("def real_function():\n    return 1\n")
    gt = {
        "repo": "x",
        "frameworks": [],
        "session_source": "generated",
        "endpoints": [
            {
                "file": "pkg/agent.py",
                "symbol": "no_such_function",
                "kind": "llm",
                "position": "outlet",
            }
        ],
    }
    (tmp_path / "GROUND_TRUTH.yaml").write_text(yaml.safe_dump(gt))
    with pytest.raises(GroundTruthError, match="no_such_function"):
        load_ground_truth(tmp_path)
    gt["endpoints"][0]["symbol"] = "real_function"
    (tmp_path / "GROUND_TRUTH.yaml").write_text(yaml.safe_dump(gt))
    assert load_ground_truth(tmp_path)["endpoints"][0]["symbol"] == "real_function"


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("kind", "database", "unknown kind"),
        ("position", "sideways", "unknown position"),
        ("file", "pkg/missing.py", "file not found"),
    ],
)
def test_validator_rejects_bad_fields(tmp_path: Path, field: str, value: str, message: str) -> None:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "agent.py").write_text("def f():\n    pass\n")
    ep = {"file": "pkg/agent.py", "symbol": "f", "kind": "llm", "position": "outlet", field: value}
    gt = {"repo": "x", "frameworks": [], "session_source": "generated", "endpoints": [ep]}
    (tmp_path / "GROUND_TRUTH.yaml").write_text(yaml.safe_dump(gt))
    with pytest.raises(GroundTruthError, match=message):
        load_ground_truth(tmp_path)


def test_hardcoded_key_repo_has_no_committed_full_key() -> None:
    """The canary key is split across literals, so no committed line matches a key pattern."""
    from telltale_core.patterns import find_secrets

    root = next(p for p in golden_repos() if p.name == "hardcoded_key")
    for path in root.rglob("*"):
        if path.is_file() and "__pycache__" not in path.parts:
            assert not find_secrets(path.read_text(encoding="utf-8")), path
