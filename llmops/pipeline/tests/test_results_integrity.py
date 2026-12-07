"""Checks on the committed results: internally consistent, pinned, and free of machine-specific paths."""
import json
from pathlib import Path

import pytest

import prepare
from common import DATA, RESULTS, metrics, sha256

SCORE_FILES = sorted(RESULTS.glob("*-[0-9]shot.json"))


def test_no_absolute_or_home_paths_in_results():
    home = str(Path.home())
    for p in sorted(RESULTS.glob("*.json")) + sorted(RESULTS.glob("*.md")):
        text = p.read_text()
        assert home not in text and "/Users/" not in text and "/home/" not in text, p.name


@pytest.mark.parametrize("path", SCORE_FILES, ids=lambda p: p.name)
def test_every_score_file_has_metrics_consistent_with_its_items(path):
    d = json.loads(path.read_text())
    m = json.loads(json.dumps(metrics([i["gold"] for i in d["items"]], [i["pred"] for i in d["items"]])))
    for k in ("n", "accuracy", "macro_f1", "invalid_answers", "per_class", "confusion"):
        assert d[k] == m[k], k


def test_manifest_pins_the_dataset_revisions_used_by_prepare():
    manifest = json.loads((DATA / "manifest.json").read_text())
    for name, rev in prepare.REVISIONS.items():
        assert manifest["sources"][name]["revision"] == rev


def test_local_data_matches_manifest_checksums():
    manifest = json.loads((DATA / "manifest.json").read_text())
    for split, info in manifest["splits"].items():
        path = DATA / f"{split}.jsonl"
        if not path.exists():
            pytest.skip("data not downloaded (make llmops-data)")
        assert sha256(path) == info["sha256"], split
