"""W01-T01/T03 doc checks: the RiseUp evidence map and the README anchors it relies on."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
RISEUP = ROOT / "docs" / "RISEUP.md"
README = ROOT / "README.md"
STATUSES = ("done", "in progress (H03)", "in progress (E01)", "N/A")
LINK = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
CODE = re.compile(r"`([^`]+)`")


def _anchors(md: Path) -> set[str]:
    heads = re.findall(r"^#{1,6} (.+)$", md.read_text(encoding="utf-8"), flags=re.M)
    return {re.sub(r"[^a-z0-9\- ]", "", h.lower()).replace(" ", "-") for h in heads}


def _rows() -> list[list[str]]:
    rows = []
    for line in RISEUP.read_text(encoding="utf-8").splitlines():
        if line.startswith("| ") and not line.startswith("| #") and "---" not in line:
            rows.append([c.strip() for c in line.strip().strip("|").split(" | ")])
    return rows


def test_W01_T03_G1_every_row_has_status_and_evidence() -> None:
    rows = _rows()
    ids = [r[0] for r in rows]
    assert len(rows) >= 30 and len(set(ids)) == len(ids)
    for item_id, item, status, evidence in rows:
        assert item and evidence, item_id
        assert status.startswith(STATUSES), (item_id, status)
        if status.startswith("N/A"):
            assert ":" in status, f"{item_id}: N/A needs a reason"
    week1 = [r for r in rows if r[0].startswith("1.")]
    assert week1 and all(r[2] == "done" for r in week1)  # W01 acceptance


def test_W01_T03_G1_links_and_paths_resolve() -> None:
    text = RISEUP.read_text(encoding="utf-8")
    readme_anchors = _anchors(README)
    for target in LINK.findall(text):
        path, _, anchor = target.partition("#")
        resolved = (RISEUP.parent / path).resolve()
        assert resolved.exists(), target
        if anchor and resolved == README:
            assert anchor in readme_anchors, target
        if anchor and resolved.suffix == ".md" and resolved != README:
            assert anchor in _anchors(resolved), target
    for token in CODE.findall(text):  # repo paths in inline code must exist
        if "/" in token and " " not in token and not token.startswith(("http", "-")):
            assert (ROOT / token.split("#")[0]).exists(), token


def test_W01_T01_G1_readme_contents_anchors_exist() -> None:
    text = README.read_text(encoding="utf-8")
    anchors = _anchors(README)
    contents = re.findall(r"^\d+\. \[[^\]]+\]\(#([^)]+)\)$", text, flags=re.M)
    assert {"who-its-for", "why-an-agent", "example-inputs", "framework-choice"} <= set(contents)
    assert {"seeing-a-runs-trace", "riseup-evidence-map"} <= set(contents)
    for anchor in contents:
        assert anchor in anchors, anchor
    assert "Telltale's own agent is the scanner" in text
