"""M15-T03: scripts/final_report.py builds FINAL_REPORT.md from STATUS.md and module reports."""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SPEC = importlib.util.spec_from_file_location("final_report", ROOT / "scripts" / "final_report.py")
assert SPEC and SPEC.loader
fr = importlib.util.module_from_spec(SPEC)
sys.modules["final_report"] = fr
SPEC.loader.exec_module(fr)

pytestmark = pytest.mark.unit

HEADER = (
    "| Module | Name | Depends on | Status | Tasks done | Test cases passing | Agent/session "
    "| Branch | Last update | Merge commit |"
)
STATUS = f"""\
# Build status

{HEADER}
|---|---|---|---|---|---|---|---|---|---|
| M00 | [Foundation](../plan/M00.md) | none | DONE | 8/8 | 42/42 | a | b | 2026-12-05 | e7dfcd3 |
| M01 | [SDK](../plan/M01.md) | M00 | DONE | 7/7 | 44/44 | a | b | 2026-12-05 | f18ed34 |
| H02 | [Accuracy](../plan/H02.md) | M01 | IN PROGRESS | 0/4 | 0/9 | a | b | 2026-12-11 | |
"""

FILLED = """\
# Mxx

## Module summary
*(Fill in when the module is DONE — see `CLAUDE.md` section 5.)*

| Field | Value |
|---|---|
| Status | DONE |

**Deviations from plan:** none worth noting

**Known gaps / follow-ups:**
- gap one
- gap two

---

## Task log
"""

TEMPLATE = """\
# H02

## Module summary
*(filled when done)*

## Task log
"""


def _tree(tmp_path: Path, **overrides: str | None) -> Path:
    (tmp_path / "STATUS.md").write_text(STATUS)
    files = {"M00": FILLED, "M01": FILLED, "H02": TEMPLATE}
    files.update(overrides)
    for mid, text in files.items():
        if text is not None:
            (tmp_path / f"{mid}.md").write_text(text)
    return tmp_path


def test_M15_T03_G1_report_matches_status_rows(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    text = fr.build(root / "STATUS.md", root)
    assert "| M00 | Foundation | DONE | 8/8 | 42/42 | e7dfcd3 |" in text
    assert "| M01 | SDK | DONE | 7/7 | 44/44 | f18ed34 |" in text
    assert "| H02 | Accuracy | IN PROGRESS | 0/4 | 0/9 | – |" in text
    assert "DONE: **2/3**; not done: H02 (IN PROGRESS)" in text
    assert "Tasks done (sum of STATUS.md): **15/19**; test cases passing: **86/95**" in text
    assert "  - gap one" in text and "  - none worth noting" in text
    assert "not written yet (module in progress)" in text


def test_M15_T03_G1_real_report_lists_every_status_module_with_its_numbers() -> None:
    """All 16 plan modules (M00–M15) plus the follow-ups, numbers copied from STATUS.md."""
    status = ROOT / "docs" / "progress" / "STATUS.md"
    modules = fr.parse_status(status)
    ids = [m.id for m in modules]
    assert [i for i in ids if re.fullmatch(r"M\d\d", i)] == [f"M{n:02d}" for n in range(16)]
    assert {"H01", "H02", "D01"} <= set(ids)
    text = fr.build(status, status.parent)
    for m in modules:
        assert f"| {m.id} | {fr._cell(m.name)} | {m.status} | {fr._cell(m.tasks)} |" in text
        assert f"| {fr._cell(m.tests)} | {m.merge} |" in text


def test_M15_T03_G1_metrics_come_from_the_scorecards() -> None:
    head, table = fr.eval_metrics()
    assert "Targets met" in head
    assert table and table[0].startswith("| suite | metric | measured")


def test_M15_T03_B1_missing_module_summary_fails(tmp_path: Path) -> None:
    root = _tree(tmp_path, M01="# M01\n\n## Task log\n")
    with pytest.raises(fr.ReportError, match="M01: M01.md has no '## Module summary' section"):
        fr.build(root / "STATUS.md", root)


def test_M15_T03_B1_done_module_with_empty_summary_fails(tmp_path: Path) -> None:
    root = _tree(tmp_path, M00=TEMPLATE)
    with pytest.raises(fr.ReportError, match="M00: DONE in STATUS.md but its Module summary"):
        fr.build(root / "STATUS.md", root)


def test_M15_T03_B1_missing_report_fails_and_writes_nothing(tmp_path: Path) -> None:
    root = _tree(tmp_path, M01=None)
    out = tmp_path / "FINAL_REPORT.md"
    rc = fr.main(["--status", str(root / "STATUS.md"), "--out", str(out)])
    assert rc == 1
    assert not out.exists()


def test_M15_T03_G1_check_mode_detects_stale_report(tmp_path: Path) -> None:
    root = _tree(tmp_path)
    out = tmp_path / "FINAL_REPORT.md"
    args = ["--status", str(root / "STATUS.md"), "--out", str(out)]
    assert fr.main(args) == 0
    assert fr.main([*args, "--check"]) == 0
    out.write_text(out.read_text() + "edited\n")
    assert fr.main([*args, "--check"]) == 1
