"""M00-T01 — Monorepo scaffold and tooling."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
PACKAGES = {
    "core": "telltale_core",
    "sdk": "telltale",
    "sensors": "telltale_sensors",
    "models": "telltale_models",
    "server": "telltale_server",
    "scanner": "telltale_scanner",
    "cli": "telltale_cli",
    "bridges/proxy": "telltale_proxy",
    "bridges/claude_code": "telltale_claude_code",
    "evals": "telltale_evals",
}


def _run(cmd: list[str], cwd: Path = ROOT, **kw) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)


def test_every_package_has_layout() -> None:
    """Extra: each workspace member has pyproject, src package and test folders."""
    root_cfg = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert sorted(root_cfg["tool"]["uv"]["workspace"]["members"]) == sorted(PACKAGES)
    for folder, module in PACKAGES.items():
        pkg = ROOT / folder
        assert (pkg / "pyproject.toml").is_file(), folder
        assert (pkg / "src" / module / "__init__.py").is_file(), folder
        assert (pkg / "tests" / "unit").is_dir(), folder
        assert (pkg / "tests" / "integration").is_dir(), folder


@pytest.mark.integration
def test_M00_T01_G1_uv_sync_on_clean_checkout(tmp_path: Path) -> None:
    """M00-T01-G1: `uv sync` on a clean checkout (tracked files only) succeeds."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv not installed")
    files = _run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"])
    assert files.returncode == 0, files.stderr
    checkout = tmp_path / "clone"
    for rel in filter(None, files.stdout.split("\0")):
        src = ROOT / rel
        if src.is_file():
            dst = checkout / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    result = _run([uv, "sync", "--locked"], cwd=checkout, timeout=600)
    assert result.returncode == 0, result.stderr[-2000:]
    probe = _run(
        [uv, "run", "python", "-c", "import telltale_core, telltale, telltale_cli"], cwd=checkout
    )
    assert probe.returncode == 0, probe.stderr


def test_M00_T01_G2_make_test_M00_collects_and_passes() -> None:
    """M00-T01-G2: `make test M=M00` maps to real test paths (collect-only avoids recursion)."""
    result = _run([sys.executable, "scripts/test_module.py", "M00", "--collect-only", "-q"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "core/tests" in result.stdout
    assert "tests collected" in result.stdout or "test" in result.stdout


def test_M00_T01_G3_lint_passes() -> None:
    """M00-T01-G3: `make lint` (ruff check + format check) passes."""
    ruff = shutil.which("ruff") or str(Path(sys.executable).parent / "ruff")
    check = _run([ruff, "check", "."])
    assert check.returncode == 0, check.stdout
    fmt = _run([ruff, "format", "--check", "."])
    assert fmt.returncode == 0, fmt.stdout


def test_M00_T01_B1_unknown_module_rejected() -> None:
    """M00-T01-B1: `make test M=M99` exits non-zero with a clear "unknown module" message."""
    result = _run([sys.executable, "scripts/test_module.py", "M99"])
    assert result.returncode != 0
    assert "unknown module 'M99'" in result.stderr
    assert "M00" in result.stderr  # lists valid modules


def test_M00_T01_B1b_missing_module_shows_usage() -> None:
    """Extra: `make test` without M= prints usage and fails."""
    result = _run([sys.executable, "scripts/test_module.py", ""])
    assert result.returncode == 2
    assert "make test M=Mxx" in result.stderr


def test_M00_T01_B2_env_file_rejected_by_pre_commit() -> None:
    """M00-T01-B2: a committed `.env` file is rejected by the pre-commit check."""
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        import check_no_env
    finally:
        sys.path.pop(0)

    assert check_no_env.main([".env"]) == 1
    assert check_no_env.main(["deploy/.env.local"]) == 1
    assert check_no_env.main([".env.example", "src/env.py", "README.md"]) == 0

    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text())
    hooks = {h["id"]: h for repo in config["repos"] for h in repo["hooks"]}
    assert "no-env-files" in hooks
    assert "check_no_env.py" in hooks["no-env-files"]["entry"]
    assert "gitleaks" in hooks


def test_env_files_are_gitignored() -> None:
    """Extra: `.env` and variants are ignored by git; `.env.example` is not."""
    ignored = _run(["git", "check-ignore", ".env", ".env.local"])
    assert ignored.stdout.split() == [".env", ".env.local"]
    example = _run(["git", "check-ignore", ".env.example"])
    assert example.returncode == 1  # not ignored


def test_marker_filter_with_no_matches_is_not_a_failure() -> None:
    """Extra (CI fix 2026-12-06): a module with tests but none matching the marker filter
    (e.g. `integration` in CI) passes; pytest's exit 5 previously failed the CI job."""
    result = _run(
        [sys.executable, "scripts/test_module.py", "M00", "-m", "sandbox and integration"]
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "no tests match" in result.stdout
