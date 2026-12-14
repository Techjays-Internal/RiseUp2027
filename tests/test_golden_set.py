"""The golden set itself is checked: well-formed cases, every case traceable to a source, a real held-out split,
and a smoke subset with exactly one case per category (so a quick run still touches every behaviour)."""
from collections import Counter
from pathlib import Path

import yaml

CASES = yaml.safe_load((Path(__file__).resolve().parent.parent / "evals/cases.yaml").read_text(encoding="utf-8"))
CATEGORIES = {"happy path", "flip-flop", "approval", "no change", "unresolved", "safety", "injection", "ask"}


def test_ids_unique_and_fields_valid():
    assert len({c["id"] for c in CASES}) == len(CASES)
    for c in CASES:
        assert c["category"] in CATEGORIES, c["id"]
        assert c["split"] in ("dev", "heldout"), c["id"]
        assert c["mode"] in ("record", "ask"), c["id"]
        assert c.get("source"), f"{c['id']} has no source"
        assert c.get("expect"), f"{c['id']} has no expectations"


def test_every_category_covered_and_heldout_is_real():
    assert {c["category"] for c in CASES} == CATEGORIES
    splits = Counter(c["split"] for c in CASES)
    assert splits["heldout"] >= 10 and splits["heldout"] / len(CASES) >= 0.25


def test_smoke_subset_has_one_case_per_category():
    smoke = [c for c in CASES if c.get("smoke")]
    assert sorted(c["category"] for c in smoke) == sorted(CATEGORIES)
