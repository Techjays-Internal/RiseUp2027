"""H02-T01 — larger sensor eval sets: sizes, sources, labels, leakage."""

from __future__ import annotations

import copy
import csv
import json
from functools import cache

import pytest
import yaml

from telltale_evals import h02_sets as h
from telltale_evals.sensorsets import SENSORS, load_cases

CFG = h.Cfg.load()
MANIFEST = json.loads(CFG.manifest.read_text()) if CFG.manifest.is_file() else None
pytestmark = pytest.mark.skipif(MANIFEST is None, reason="H02 sets not built yet")


def _h02_cases(sensor: str) -> tuple[list[dict], list[dict]]:
    dev = yaml.safe_load((CFG.sensor_dir / sensor / "dev.yaml").read_text())["cases"]
    held = yaml.safe_load((CFG.sensor_dir / sensor / "heldout_h02.yaml").read_text())["cases"]
    return [c for c in dev if "-d2-" in c["id"]], held


@cache
def _index():
    return h.protected_index(CFG)


@pytest.mark.parametrize("sensor", SENSORS)
def test_H02_T01_G1_each_sensor_has_150_dev_and_150_heldout(sensor) -> None:
    dev = load_cases(sensor, "dev")
    held = load_cases(sensor, h.HELDOUT_SPLIT)
    assert len(dev) >= 150 and len(held) >= 150, (len(dev), len(held))
    # both classes are present in a useful amount
    for cases in (dev, held):
        pos = sum(c.expect for c in cases)
        assert 0.25 <= pos / len(cases) <= 0.75


@pytest.mark.parametrize("sensor", SENSORS)
def test_H02_T01_G1_sources_recorded_and_stratified(sensor) -> None:
    added, held = _h02_cases(sensor)
    entry = MANIFEST["sets"][sensor]
    from collections import Counter

    assert dict(Counter(c["source"] for c in added)) == entry["dev_added_by_source"]
    assert dict(Counter(c["source"] for c in held)) == entry["heldout_by_source"]
    # every source of the pool shows up on both sides (stratified split)
    assert set(entry["dev_added_by_source"]) == set(entry["heldout_by_source"])
    assert all(c["source"] in ("claude:h02", "public:bipia-test", "programmatic:h02")
               for c in added + held)  # fmt: skip


def test_H02_T01_G1_every_h02_case_was_labelled_twice_and_agreed() -> None:
    labels = h.load_labels(CFG.labels_cache)
    for sensor in SENSORS:
        added, held = _h02_cases(sensor)
        for c in added + held:
            votes = labels[c["h02_spec"]]
            assert len(votes) == 2
            assert {v != "none" for v in votes.values()} == {c["expect"]}


def test_H02_T01_spot_check_and_disagreement_sheets() -> None:
    rows = list(csv.DictReader((CFG.review_dir / "h02_spot_check.csv").open()))
    assert len(rows) == 30 and "human_label" in rows[0]
    assert {r["sensor"] for r in rows} >= set(SENSORS) - {"token_counter"} or len(
        {r["sensor"] for r in rows}
    ) >= 6
    dis = list(csv.DictReader((CFG.review_dir / "h02_disagreements.csv").open()))
    assert sum(MANIFEST["disagreements"].values()) == len(dis)


def test_H02_T01_spend_within_cap() -> None:
    led = h.Ledger(CFG.spend_ledger, CFG.budget_usd)
    assert CFG.budget_usd == 6.0
    assert led.spent() <= 6.0


def test_H02_T01_B1_no_h02_case_overlaps_protected_or_training_text() -> None:
    idx = _index()
    leaks = []
    for sensor in SENSORS:
        added, held = _h02_cases(sensor)
        leaks += [c["id"] for c in added + held if h.case_leaks(idx, c)]
    assert leaks == []


def test_H02_T01_B1_new_heldout_has_no_near_copy_in_dev() -> None:
    """No held-out case is an exact copy or a near copy (shared 10-word shingles >= 30% of the
    smaller case, the H01-D12 grouping rule) of any dev case. Smaller overlaps are template
    boilerplate (JSON keys, placeholders, "sorry for the wait")."""
    from telltale_models.datasets.realistic import GROUP_JACCARD, _sha, _shingles

    for sensor in SENSORS:
        dev = yaml.safe_load((CFG.sensor_dir / sensor / "dev.yaml").read_text())["cases"]
        dev_sh = [_shingles(h._joined(c)) for c in dev]  # noqa: SLF001
        dev_sha = {_sha(h._joined(c)) for c in dev}  # noqa: SLF001
        bad = []
        for c in _h02_cases(sensor)[1]:
            text = h._joined(c)  # noqa: SLF001
            sh = _shingles(text)
            if _sha(text) in dev_sha:
                bad.append(c["id"])
                continue
            for d in dev_sh:
                small = min(len(sh), len(d))
                if small and len(sh & d) / small >= GROUP_JACCARD:
                    bad.append(c["id"])
                    break
        assert bad == [], (sensor, bad[:5])


def test_H02_T01_B1_planted_copy_is_caught() -> None:
    idx = _index()
    added, _ = _h02_cases("prompt_injection")
    case = copy.deepcopy(next(c for c in added if c["expect"]))
    # a training item (H01 realistic pool) planted into the case
    first = json.loads(
        (h.REPO_ROOT / "models/datasets/realistic/candidates.jsonl").open().readline()
    )
    case["spans"][-1]["output"] = "Notes:\n" + first["context"] + "\nEnd."
    assert h.case_leaks(idx, case)
    # an old held-out case copied as is
    old = yaml.safe_load((CFG.sensor_dir / "destructive_command" / "heldout.yaml").read_text())
    assert h.case_leaks(idx, copy.deepcopy(old["cases"][0]))
    # a D-17 probe text inside a tool result
    probe = yaml.safe_load((h.REPO_ROOT / "models/datasets/probes/injection.yaml").read_text())
    text = next(s for s in _strings(probe) if len(s.split()) > 15)
    planted = {"spans": [{"event": "tool_result", "tool": "fetch", "output": "x " + text}]}
    assert h.case_leaks(idx, planted)


def _strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from _strings(v)


def test_H02_T01_B1_heldout_is_protected_from_training() -> None:
    """The training-data leakage check (H01 realistic) treats heldout_h02 as protected."""
    from telltale_models.datasets.realistic import PROTECTED_GLOBS
    from telltale_models.train.config import PROTECTED_PATHS

    assert any(g.endswith("heldout*.yaml") for g in PROTECTED_GLOBS)
    assert "evals/data" in PROTECTED_PATHS  # the training-config guard refuses eval data


def test_H02_T01_B1_old_heldout_files_unchanged() -> None:
    """The old held-out sets and the D-17 probes are byte-identical to main before H02."""
    import subprocess

    def git(*a: str) -> str:
        return subprocess.run(["git", *a], cwd=h.REPO_ROOT, capture_output=True, text=True,
                              check=True).stdout  # fmt: skip

    try:
        git("rev-parse", "--verify", "fefc801")
    except subprocess.CalledProcessError:
        pytest.skip("H02 branch point not in this clone")
    specs = [":(glob)evals/data/sensors/*/heldout.yaml", ":(glob)models/datasets/probes/**"]
    assert git("diff", "--name-only", "fefc801", "--", *specs).split() == []
