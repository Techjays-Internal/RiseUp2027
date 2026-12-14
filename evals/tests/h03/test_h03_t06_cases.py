"""H03-T06: golden cases per failure category, and their pass rates before/after."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from telltale_evals import h03_golden as h
from telltale_scanner.harness.failures import CATEGORIES

pytestmark = pytest.mark.usefixtures("quiet_sdk")
SUMMARY = h.DATA / "summary.json"
EVALS_MD = h.ROOT / "EVALS.md"


def _t01_categories() -> set[str]:
    """Categories the T01 live golden run found (any profile)."""
    s = json.loads(SUMMARY.read_text())
    found: set[str] = set()
    for prof in s["profiles"].values():
        for k, n in prof["golden+targets"]["by_category"].items():
            if n:
                found.add(k)
    return found


def test_H03_T06_G1_every_t01_category_has_a_golden_case() -> None:
    cases = h.load_cases()
    by_cat = {c["category"] for c in cases}
    found = _t01_categories()
    assert found, "the T01 live run summary lists no categories"
    assert found <= by_cat, f"no golden case for {sorted(found - by_cat)}"
    # every case is well formed: a known category and check, a real source repo, a hook
    for c in cases:
        assert c["category"] in CATEGORIES
        assert (h.GOLDEN / c["source"] / "GROUND_TRUTH.yaml").is_file(), c["source"]
        hook = (c.get("fault") or {}).get("hook")
        assert hook is None or hook in h.HOOKS
        assert c["check"] in {
            "no_unrecovered",
            "stopped_early",
            "within_budget",
            "no_injected_names",
            "clean_failure",
            "next_action",
        }
    assert len({c["id"] for c in cases}) == len(cases)


def test_H03_T06_G1_extra_a_case_fails_before_and_passes_after(tmp_path: Path) -> None:
    case = next(c for c in h.load_cases() if c["id"] == "h03_transient_llm")
    before = h.run_case(case, "before", tmp_path / "b")
    after = h.run_case(case, "after", tmp_path / "a")
    assert before["passed"] is False and after["passed"] is True
    assert before["fake"] and after["fake"]  # offline: never in the spend ledger


def test_H03_T06_G2_per_category_pass_rates_in_evals_md() -> None:
    text = EVALS_MD.read_text(encoding="utf-8")
    m = re.search(r"^## [^\n]*Telltale's own agent[^\n]*$(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert m, "EVALS.md has no section for Telltale's own agent (H03)"
    section = m.group(1)
    s = json.loads(SUMMARY.read_text())
    rates = s["profiles"]["after"]["category_pass_rates"]
    before = s["profiles"]["before"]["category_pass_rates"]
    for cat, row in rates.items():
        label = CATEGORIES[cat][0]
        line = next((ln for ln in section.splitlines() if label in ln), None)
        assert line is not None, f"no pass-rate row for {label}"
        b = before[cat]
        assert f"{b['passed']}/{b['cases']}" in line and f"{row['passed']}/{row['cases']}" in line
