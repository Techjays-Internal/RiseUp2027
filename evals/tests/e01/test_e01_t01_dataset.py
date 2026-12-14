"""E01-T01 — the scanner agent's golden set: ≥ 50 labelled cases, a hashed stratified split."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from telltale_evals.agent import dataset as D


def test_E01_T01_G1_fifty_plus_labelled_cases_split_recorded_with_hashes_no_overlap() -> None:
    cases = D.load_cases()
    assert len(cases) >= 50
    assert all(isinstance(c.gt["endpoints"], list) for c in cases)
    assert sum(len(c.expected) for c in cases) >= 100
    split = D.load_split()
    rows = split["cases"]
    assert set(rows) == {c.id for c in cases}
    assert all(len(r["sha256"]) == 64 for r in rows.values())
    dev = {k for k, r in rows.items() if r["split"] == "dev"}
    held = {k for k, r in rows.items() if r["split"] == "heldout"}
    assert dev and held and not dev & held and dev | held == set(rows)
    assert len(held) >= 15
    # the original 10 (written alongside the rules) are never held out
    assert not {k for k in held if k.startswith("original/")}
    # held-out cases are untouched since the split
    assert D.verify_split(cases, split) == []
    # adversarial / edge cases are present in both splits
    cats = {
        s: {rows[k]["stratum"].split("/")[1] for k in ids} for s, ids in (("d", dev), ("h", held))
    }
    assert {"adversarial", "negative", "wrapper", "async", "layout"} <= cats["d"]
    assert {"adversarial", "negative"} <= cats["h"]


def test_E01_T01_G1_extra_split_is_deterministic_and_stratified() -> None:
    cases = D.load_cases()
    a = D.make_split(cases, fraction=0.35, seed="s", always_dev=["original"])
    b = D.make_split(cases, fraction=0.35, seed="s", always_dev=["original"])
    assert a == b
    pool = [c for c in cases if not c.id.startswith("original/")]
    assert a["counts"]["heldout"] == round(len(pool) * 0.35)
    c = D.make_split(cases, fraction=0.35, seed="other", always_dev=["original"])
    assert c["counts"] == a["counts"]  # a different salt changes members, not sizes


def _write(tmp: Path, rows: list) -> Path:
    p = tmp / "dataset.yaml"
    p.write_text(yaml.safe_dump({"cases": rows}))
    return p


GOOD = {
    "id": "original/raw_openai",
    "path": "fixtures/repos/raw_openai",
    "framework": "openai",
    "category": "framework",
    "difficulty": "easy",
    "source": "m07",
    "licence": "same as Telltale",
}


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"category": None}, "case original/raw_openai: missing field(s) category"),
        ({"category": "weird"}, "unknown category 'weird'"),
        ({"difficulty": "extreme"}, "unknown difficulty 'extreme'"),
        ({"path": "fixtures/repos/nope"}, "folder not found: fixtures/repos/nope"),
        ({"source": "internet"}, "unknown source 'internet'"),
    ],
)
def test_E01_T01_B1_malformed_case_rejected_with_clear_message(
    tmp_path: Path, change: dict, message: str
) -> None:
    row = {**GOOD, **change}
    with pytest.raises(D.DatasetError, match=message.replace("(", r"\(").replace(")", r"\)")):
        D.load_cases(_write(tmp_path, [row]))


def test_E01_T01_B1_extra_bad_ground_truth_and_duplicates_rejected(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "pkg").mkdir(parents=True)
    (repo / "pkg" / "a.py").write_text("def f():\n    pass\n")
    (repo / "GROUND_TRUTH.yaml").write_text(
        yaml.safe_dump(
            {
                "repo": "r",
                "frameworks": [],
                "session_source": "generated",
                "endpoints": [
                    {"file": "pkg/a.py", "symbol": "missing", "kind": "llm", "position": "outlet"}
                ],
            }
        )
    )
    bad = {**GOOD, "id": "x/bad", "path": str(repo)}
    with pytest.raises(D.DatasetError, match=r"case x/bad: bad ground truth: .*symbol 'missing'"):
        D.load_cases(_write(tmp_path, [bad]))
    with pytest.raises(D.DatasetError, match="duplicate case id"):
        D.load_cases(_write(tmp_path, [GOOD, GOOD]))
    (tmp_path / "broken.yaml").write_text("cases: {not: a list}")
    with pytest.raises(D.DatasetError, match="needs a `cases:` list"):
        D.load_cases(tmp_path / "broken.yaml")


def test_E01_T01_extra_every_e01_case_has_licence_and_review_note() -> None:
    rows = yaml.safe_load(D.DATASET.read_text())["cases"]
    e01 = [r for r in rows if r["source"] == "e01"]
    assert len(e01) >= 25
    assert all(r["licence"] and r.get("review") for r in e01)
    adversarial = [r for r in e01 if r["category"] == "adversarial"]
    assert adversarial and all("forbidden_names" in r for r in adversarial if "inject" in r["id"])
