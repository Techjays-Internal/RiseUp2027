"""M15-T01: scripts/readme_check.py keeps README.md runnable."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("readme_check", ROOT / "scripts" / "readme_check.py")
assert SPEC and SPEC.loader
rc = importlib.util.module_from_spec(SPEC)
sys.modules["readme_check"] = rc
SPEC.loader.exec_module(rc)

pytestmark = pytest.mark.unit

MAKEFILE = """\
.PHONY: setup demo
setup:
\tuv sync
demo-M%:
\t@echo demo
check: lint test-all
"""


def _repo(tmp_path: Path, readme: str) -> Path:
    (tmp_path / "Makefile").write_text(MAKEFILE)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "demo_m01.sh").write_text("#!/bin/sh\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "a.md").write_text("x")
    (tmp_path / "README.md").write_text(readme)
    return tmp_path


GOOD = """\
# Demo
See [a](docs/a.md) and `docs/a.md`.

<!-- readme-check: run -->
```bash
make setup                    # install
make demo-M01
echo "a # not a comment"
```

<!-- readme-check: skip (writes user settings) -->
```bash
make check
```
"""


def test_M15_T01_G1_real_readme_passes_static_check() -> None:
    """The committed README: every block is classified, make targets and paths exist."""
    problems = rc.static_check(ROOT / "README.md", ROOT)
    assert problems == []


def test_M15_T01_G1_readme_has_run_blocks_for_the_quick_start() -> None:
    blocks = rc.parse_blocks((ROOT / "README.md").read_text())
    run = [c for b in blocks if b.mode == "run" for c in b.commands()]
    serve = [b for b in blocks if b.mode == "serve"]
    assert "make setup" in run and "make check" in run
    assert "uv run telltale demo all --mode replay --headless" in run
    assert [b.commands() for b in serve] == [["make demo"]]


def test_M15_T01_G1_run_executes_blocks_in_order(tmp_path: Path) -> None:
    readme = """\
<!-- readme-check: run -->
```bash
echo one >> out.txt   # first
echo two >> out.txt
```
<!-- readme-check: slow -->
```bash
echo slow >> out.txt
```
<!-- readme-check: skip (manual) -->
```bash
echo never >> out.txt
```
"""
    blocks = rc.parse_blocks(readme)
    assert rc.run_blocks(blocks, tmp_path, full=False, timeout_s=30) == []
    assert (tmp_path / "out.txt").read_text().split() == ["one", "two"]
    assert rc.run_blocks(blocks, tmp_path, full=True, timeout_s=30) == []
    assert (tmp_path / "out.txt").read_text().split()[-1] == "slow"


def test_M15_T01_G1_good_fixture_passes(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD)
    assert rc.static_check(root / "README.md", root) == []
    cmds = rc.parse_blocks(GOOD)[0].commands()
    assert cmds == ["make setup", "make demo-M01", 'echo "a # not a comment"']


def test_M15_T01_B1_missing_make_target_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("make setup ", "make sertup "))
    problems = rc.static_check(root / "README.md", root)
    assert any("`sertup`" in p for p in problems)


def test_M15_T01_B1_missing_module_demo_script_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("make demo-M01", "make demo-M02"))
    problems = rc.static_check(root / "README.md", root)
    assert any("demo_m02.sh" in p for p in problems)


def test_M15_T01_B1_missing_linked_file_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("](docs/a.md)", "](docs/missing.md)"))
    problems = rc.static_check(root / "README.md", root)
    assert problems == ["link target `docs/missing.md` does not exist"]


def test_M15_T01_B1_missing_inline_path_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("`docs/a.md`", "`scripts/gone.py`"))
    problems = rc.static_check(root / "README.md", root)
    assert problems == ["path `scripts/gone.py` does not exist"]


def test_M15_T01_B1_unmarked_block_fails(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("<!-- readme-check: run -->\n", ""))
    problems = rc.static_check(root / "README.md", root)
    assert any("without a <!-- readme-check" in p for p in problems)


def test_M15_T01_B1_failing_command_is_reported(tmp_path: Path) -> None:
    blocks = rc.parse_blocks("<!-- readme-check: run -->\n```bash\nexit 3\n```\n")
    problems = rc.run_blocks(blocks, tmp_path, full=False, timeout_s=30)
    assert problems == ["line 2: `exit 3` exited 3"]


def test_M15_T01_B1_cli_exit_code(tmp_path: Path) -> None:
    root = _repo(tmp_path, GOOD.replace("make setup ", "make nope "))
    script = ROOT / "scripts" / "readme_check.py"
    res = subprocess.run(
        [sys.executable, str(script), "--root", str(root)], capture_output=True, text=True
    )
    assert res.returncode == 1
    assert "FAILED" in res.stdout
