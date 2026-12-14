"""E01-T06 — held-out run once (logged); EVALS.md agent sections regenerate."""

from __future__ import annotations

from telltale_evals import evalsdoc
from telltale_evals.agent import doc as Doc


def test_E01_T06_G1_heldout_log_has_exactly_one_e01_entry_and_evals_doc_regenerates() -> None:
    uses = Doc.heldout_uses()
    assert len(uses) == 1 and uses[0]["suite"] == "agent.heldout"
    text = evalsdoc.render()
    assert "## Agent evals: the scanner (E01, week 3)" in text
    for heading in (
        "### What is measured and why",
        "### Baseline (dev, 3 live runs) and variance",
        "### Weakened agents (the evals can fail)",
        "### Naming judge vs the user's hand labels",
        "### Improvements (one change at a time, dev re-run after each)",
        "### Baseline vs final, and held-out (run once)",
    ):
        assert heading in text, heading
    assert "1 logged E01 run(s)" in text
    assert evalsdoc.main(["--check"]) == 0, "EVALS.md is stale: run `make evals-doc`"
