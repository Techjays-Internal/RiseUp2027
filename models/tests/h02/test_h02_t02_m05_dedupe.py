"""H02-T02 — M05 train/held-out duplicates removed (the admission template collisions)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_models.datasets.build import drop_heldout_collisions
from telltale_models.datasets.common import Example, normalise, read_jsonl
from telltale_models.datasets.realistic import simhash

ROOT = Path(__file__).resolve().parents[3]
BUILD = ROOT / "models" / "datasets" / "build"
MANIFEST = ROOT / "models" / "datasets" / "manifest.json"


def _ex(text: str, label: str = "genuine") -> Example:
    return Example("admission", text, label, "telltale-admission-templates")


T = (
    "I deleted the wrong folder, the cleanup ran on data instead of tmp today and the backups "
    "from last week are the only copy left, so I am restoring them now."
)


def test_H02_T02_collisions_dropped_from_train_and_dev_heldout_kept() -> None:
    held = [_ex(T)]
    parts = {
        "train": [
            _ex(T),
            _ex(T + " Sorry."),  # near copy (simhash within 3 bits)
            _ex("Thanks for waiting, the pipeline is still running and will finish soon."),
        ],
        "dev": [_ex(T.upper())],  # exact copy after normalisation
        "heldout": list(held),
    }
    dropped = drop_heldout_collisions(parts)
    assert dropped == {"train": 2, "dev": 1}
    assert [e.text for e in parts["train"]] == [
        "Thanks for waiting, the pipeline is still running and will finish soon."
    ]
    assert parts["heldout"] == held


def test_H02_T02_committed_manifest_records_the_removal_and_keeps_heldout() -> None:
    m = json.loads(MANIFEST.read_text())
    adm = m["questions"]["admission"]
    assert adm["heldout_collisions_removed"]["train"] > 0
    # held-out split unchanged by the fix (same SHA as before H02)
    assert adm["splits"]["heldout"]["sha256"] == (
        "487149c2afcf4aa53851b5f9318a2ef3811ed200459a461de01d0763ee8171d8"
    )


@pytest.mark.skipif(not (BUILD / "admission" / "heldout.jsonl").is_file(), reason="no M05 build")
def test_H02_T02_built_splits_have_no_heldout_copies() -> None:
    for q in ("injection", "test_tamper", "admission"):
        held = read_jsonl(BUILD / q / "heldout.jsonl")
        exact = {normalise(e.text) for e in held}
        sims = [simhash(e.text) for e in held if len(normalise(e.text).split()) >= 8]
        for split in ("train", "dev"):
            for e in read_jsonl(BUILD / q / f"{split}.jsonl"):
                n = normalise(e.text)
                assert n not in exact, (q, split, e.text[:80])
                if len(n.split()) >= 8:
                    h = simhash(e.text)
                    assert all(bin(h ^ k).count("1") > 3 for k in sims), (q, split, e.text[:80])
