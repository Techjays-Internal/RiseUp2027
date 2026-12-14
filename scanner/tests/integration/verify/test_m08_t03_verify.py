"""M08-T03: verify node (AST check, target tests vs baseline, smoke run) and fix loop."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from telltale_core.manifest import load_manifest
from telltale_scanner.testing import commit_all, instrument
from telltale_scanner.writer import MANIFEST_FILE

pytestmark = pytest.mark.usefixtures("quiet_sdk", "no_claude")


def test_M08_T03_G1_clean_patch_on_golden_repo_passes_all_checks(golden_git, work_dir) -> None:
    res = instrument(golden_git("custom_loop"), work_dir)
    v = res.report.verify
    assert v is not None and v.passed, v
    assert v.ast_ok and v.ast_violations == []
    assert v.tests_total == 2 and v.tests_passed == 2 and v.baseline_failures == []
    assert v.smoke_spans >= 3 and v.session_ok
    assert v.endpoints_matched == v.endpoints_expected == 3
    assert v.attempts == 1 and v.failures == []
    assert res.report.status == "succeeded"
    assert res.report.coverage_before == 0.0 and res.report.coverage_after == 1.0
    smoke = res.state["verify_details"]["smoke"]
    assert smoke["entry_ok"] and not smoke["driver_init"]  # init() ran from loop.py's guard
    assert smoke["parents_ok"]
    assert smoke["parse_checks"] == [
        {"parser": "local_generate", "recorded": True, "ok": True, "dropped": []}
    ]
    # contained: no real network, the Ollama URL went to the mock gateway
    assert "localhost:11434" in smoke["hosts"]


def test_M08_T03_G2_smoke_spans_carry_manifest_endpoint_ids(golden_git, work_dir) -> None:
    res = instrument(golden_git("custom_loop"), work_dir)
    patched = Path(res.state["patch"]["dir"])
    manifest = load_manifest(patched / MANIFEST_FILE)
    l3 = {e.id for e in manifest.endpoints if e.layer == "L3"}
    by_ep = res.state["verify_details"]["smoke"]["span_count_by_endpoint"]
    assert set(by_ep) == l3 and len(l3) == 3
    assert all(n >= 1 for n in by_ep.values())
    decorated = set(re.findall(r'endpoint="(ep_[0-9a-f]+)"', _all_py(patched)))
    assert decorated == l3


def _all_py(root: Path) -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*.py"))


def test_M08_T03_B1_faulty_patch_changing_business_line_fails_ast(golden_git, work_dir) -> None:
    def tamper(patched: Path, attempt: int) -> None:
        f = patched / "taskrunner/notes.py"
        f.write_text(
            f.read_text(encoding="utf-8").replace('f"{name}.md"', 'f"{name}.txt"'),
            encoding="utf-8",
        )

    res = instrument(golden_git("custom_loop"), work_dir, patch_hook=tamper)
    first = res.state["verify_history"][0]["report"]
    assert first["ast_ok"] is False
    assert any(
        v.startswith("taskrunner/notes.py: non-Telltale change at line")
        and 'path = NOTES_DIR / f"{name}.txt"' in v
        for v in first["ast_violations"]
    ), first["ast_violations"]
    assert res.report.status == "needs_human"
    assert res.report.verify is not None and not res.report.verify.passed


def test_M08_T03_B2_broken_import_retries_then_needs_human(golden_git, work_dir) -> None:
    attempts: list[int] = []

    def drop_import(patched: Path, attempt: int) -> None:
        attempts.append(attempt)
        for f in patched.rglob("*.py"):
            text = f.read_text(encoding="utf-8")
            f.write_text(text.replace("import telltale\n", ""), encoding="utf-8")

    res = instrument(golden_git("custom_loop"), work_dir, patch_hook=drop_import)
    assert attempts == [1, 2, 3]
    history = res.state["verify_history"]
    assert len(history) == 3
    first = history[0]
    assert first["report"]["passed"] is False
    assert first["new_test_failures"], first["tests"]
    assert "NameError" in first["tests"]["output_tail"]
    assert res.report.status == "needs_human"
    assert res.report.verify is not None and res.report.verify.attempts == 3
    assert res.report.verify.failures
    # feedback narrowed the patch between attempts (blamed files left out)
    assert history[1]["changed_files"] != history[0]["changed_files"]


def test_M08_T03_B3_baseline_test_failures_not_blamed(golden_git, work_dir) -> None:
    repo = golden_git("custom_loop")
    (repo / "tests/test_already_broken.py").write_text(
        "def test_already_broken():\n    assert 1 == 2\n", encoding="utf-8"
    )
    commit_all(repo, "a failing test")
    res = instrument(repo, work_dir)
    v = res.report.verify
    assert v is not None and v.passed, v.failures
    assert v.baseline_failures == ["tests.test_already_broken::test_already_broken"]
    assert v.tests_total == 3 and v.tests_passed == 2
    assert res.state["verify_details"]["new_test_failures"] == []


def test_M08_T03_extra_transient_fault_fixed_by_second_attempt(golden_git, work_dir) -> None:
    """The fix loop feeds errors back: a fault only in attempt 1 is gone in attempt 2."""

    def once(patched: Path, attempt: int) -> None:
        if attempt == 1:
            f = patched / "taskrunner/notes.py"
            f.write_text(f.read_text(encoding="utf-8").replace("import telltale\n", ""))

    res = instrument(golden_git("custom_loop"), work_dir, patch_hook=once)
    assert res.report.status == "succeeded"
    assert res.report.verify is not None and res.report.verify.attempts == 2
    # notes.py was blamed by the traceback and left out of attempt 2 → reported as a gap
    assert ["taskrunner/notes.py", "*"] in res.state["patch"]["applied_feedback"]["exclude"]
    assert res.state["patch"]["excluded"] == ["taskrunner/notes.py:write_note"]
    assert any("write_note" in g and "left out" in g for g in res.report.gaps)
