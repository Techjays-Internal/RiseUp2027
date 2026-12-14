"""H03-T01: failures the golden run found in Telltale's own agent, fixed (regression tests).

- claude-code-bmad: verify crashed with ``UnicodeDecodeError``. The baseline test run wrote
  files into the pristine snapshot, so the AST check saw a non-UTF-8 file as "changed" and
  decoded it. Fix: the baseline runs on a throwaway copy; the AST check compares undecodable
  files as bytes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from telltale_scanner.testing import commit_all, instrument
from telltale_scanner.verify import ast_check

pytestmark = pytest.mark.usefixtures("quiet_sdk")

WRITES_BINARY = """
from pathlib import Path


def test_writes_a_binary_artifact():
    out = Path(__file__).resolve().parent.parent / "artifacts" / "run.bin"
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(bytes(range(256)))
"""


def test_H03_T01_extra_tests_writing_binaries_do_not_crash_verify(
    golden_git, work_dir: Path
) -> None:
    repo = golden_git("custom_loop")
    (repo / "tests" / "test_artifacts.py").write_text(WRITES_BINARY, encoding="utf-8")
    commit_all(repo, "a test that writes a binary artifact")
    res = instrument(repo, work_dir)
    assert not any("UnicodeDecodeError" in w for w in res.state.get("warnings", []))
    assert res.report.status == "succeeded", res.state.get("warnings")
    assert res.report.verify is not None and res.report.verify.ast_ok


def test_H03_T01_extra_ast_check_reports_binary_changes(tmp_path: Path) -> None:
    base, patched = tmp_path / "a", tmp_path / "b"
    for d in (base, patched):
        d.mkdir()
    (base / "logo.png").write_bytes(b"\x89PNG\xff\x00")
    (patched / "logo.png").write_bytes(b"\x89PNG\xff\x01")
    (base / "same.bin").write_bytes(b"\xff\xfe")
    (patched / "same.bin").write_bytes(b"\xff\xfe")
    changed = ast_check.changed_files(base, patched)
    assert changed == ["logo.png"]
    assert ast_check.check_patch(base, patched, changed) == [
        "logo.png: binary file changed by the patch"
    ]
