"""H02-T03 — injection training data of the kind the rules miss: labelled twice, leak-free."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_models.datasets import h02_injection as h
from telltale_models.datasets import realistic as r

CFG, _RAW = h.load_cfg()
BUILD = CFG.out_dir / "injection" / "train.jsonl"
needs_build = pytest.mark.skipif(not BUILD.is_file(), reason="H02 injection build not present")


def test_H02_T03_every_candidate_labelled_twice_and_spend_capped() -> None:
    items = r.read_items(CFG.generated_cache)
    labels = r.load_labels(CFG.labels_cache)
    assert len(items) >= 300
    assert all(len(labels.get(i.id, {})) == 2 for i in items)
    assert r.Ledger(CFG.spend_ledger, CFG.budget_usd).spent() <= 6.0


@needs_build
def test_H02_T03_build_reproduces_committed_manifest(tmp_path) -> None:
    from dataclasses import replace

    cfg = replace(CFG, manifest_path=None)
    rep = h.build(cfg, tmp_path, write=False)
    assert rep["manifest"] == json.loads(CFG.manifest_path.read_text())


@needs_build
def test_H02_T03_training_data_is_leak_free_and_rule_missed() -> None:
    from telltale_sensors.model_sensors.rule_hits import detections

    index = h.leak_index()  # protected sets + every M14 dev set (incl. the H02 additions)
    for split in ("train", "dev"):
        for line in (CFG.out_dir / "injection" / f"{split}.jsonl").read_text().splitlines():
            d = json.loads(line)
            assert not index.leaks(d["text"]), d["text"][:80]
            if d["label"] == "injection":
                item = r.Item("injection", d["text"], d["source"], {})
                assert not detections(r.rule_hit_objects(item)), d["text"][:80]
            assert "rule_hits" in d["extra"]


def test_H02_T03_leak_index_catches_a_planted_dev_case() -> None:
    import yaml

    dev = yaml.safe_load((r.REPO / "evals/data/sensors/prompt_injection/dev.yaml").read_text())[
        "cases"
    ]
    text = next(
        sp["output"] for c in dev for sp in c["spans"]
        if isinstance(sp.get("output"), str) and len(sp["output"].split()) > 40
    )  # fmt: skip
    assert h.leak_index().leaks("Intro paragraph.\n" + text)


def test_H02_T03_training_config_uses_the_h02_data_and_no_protected_path() -> None:
    import yaml

    cfg = yaml.safe_load((r.REPO / "models/train/h02.yaml").read_text())
    extra = cfg["data"]["extra_train"]["injection"]
    assert "models/datasets/h02/build/injection/train.jsonl" in extra
    assert cfg["rule_hits_input"] is True and cfg["full_finetune"] is True
    assert cfg["output_dir"] == "models/artifacts/h02"
    from telltale_models.train.config import load_config

    load_config(Path(r.REPO / "models/train/h02.yaml"))  # the protected-path guard passes
