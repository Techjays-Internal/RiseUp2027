"""E01-T05 — improvements with evidence: a before/after table for every kept change."""

from __future__ import annotations

from telltale_evals.agent import doc as Doc
from telltale_evals.agent import report as R
from telltale_evals.suites import agent as A


def test_E01_T05_G1_before_after_table_for_each_kept_change_no_regression() -> None:
    idx = R.load_index()
    changes = idx["changes"]
    kept = [c for c in changes if c.get("kept")]
    assert len(kept) >= 2
    base = R.variance([A.scored(t) for t in idx["baseline"]])
    rows = {r["id"]: r for r in A.change_rows(idx, base)}
    text = "\n".join(Doc.section())
    for ch in kept:
        row = rows[ch["id"]]
        assert row["regressions"] == [], (ch["id"], row["regressions"])
        assert row["after"] is not None and row["before"] is not None
        hi = R.HIGHER[ch["metric"]]
        assert (row["after"] > row["before"]) if hi else (row["after"] < row["before"])
        assert f"**{ch['id']} — " in text  # its before/after table is in EVALS.md
        assert ch.get("commit"), "each kept change names its commit"


def test_E01_T05_G1_extra_regression_check_catches_a_cost_regression() -> None:
    """C1a (not kept) raised naming scores but cost ×2.9: the check reports it."""
    idx = R.load_index()
    base = R.variance([A.scored(t) for t in idx["baseline"]])
    rows = {r["id"]: r for r in A.change_rows(idx, base)}
    reverted = [c for c in idx["changes"] if not c.get("kept")]
    assert reverted and all(rows[c["id"]]["regressions"] for c in reverted)
    before = {"discovery.recall": 0.95, "efficiency.cost_mean": 0.02, "efficiency.seconds_p95": 10}
    after = {"discovery.recall": 0.94, "efficiency.cost_mean": 0.024, "efficiency.seconds_p95": 40}
    assert A.regressions(before, after, 0.02) == []  # within tolerance; wall time not gated
    after2 = {**after, "discovery.recall": 0.90, "efficiency.cost_mean": 0.03}
    assert len(A.regressions(before, after2, 0.02)) == 2
