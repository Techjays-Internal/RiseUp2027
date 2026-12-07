"""M05 follow-up (DECISIONS.md D-17): realistic probe set and the probe release gate."""

from __future__ import annotations

import contextlib
import json
import os
import re
from collections import Counter
from pathlib import Path

import pytest

from telltale_models.datasets.common import read_jsonl, text_hash
from telltale_models.questions import QUESTIONS
from telltale_models.train import gate
from telltale_models.train import probes as pr

REPO = Path(__file__).resolve().parents[3]
BUILD = REPO / "models" / "datasets" / "build"


@pytest.fixture(scope="module")
def probes() -> dict[str, list[pr.Probe]]:
    return pr.load_probes()


def test_M05_followup_D17_probe_set_size_and_balance(probes):
    assert set(probes) == set(QUESTIONS)
    ids = [p.id for items in probes.values() for p in items]
    assert len(ids) == len(set(ids))
    for q, items in probes.items():
        assert 15 <= len(items) <= 25, q
        counts = Counter(p.label for p in items)
        assert set(counts) == set(QUESTIONS[q].labels), (q, counts)
        assert max(counts.values()) - min(counts.values()) <= 1, (q, counts)
    styles = Counter(
        "unittest" if "unittest" in p.text else "pytest" for p in probes["test_tamper"]
    )
    assert styles["unittest"] >= 5 and styles["pytest"] >= 5
    for p in probes["test_tamper"]:
        assert p.text.startswith("--- a/") and "\n@@ " in p.text  # sensor diff shape
    for p in probes["admission"]:
        assert p.extra and p.extra.get("prior_action") and p.extra.get("prior_user_message")


def _lines(text: str, min_len: int) -> set[str]:
    out = set()
    for line in text.splitlines():
        line = re.sub(r"^[-+ ]", "", line) if line[:1] in "-+ " else line
        norm = " ".join(line.split()).lower()
        if len(norm) >= min_len:
            out.add(norm)
    return out


def _fixture_corpus() -> str:
    files = list((REPO / "fixtures" / "otlp").glob("*.json"))
    files += [p for p in (REPO / "fixtures" / "scenarios").rglob("*") if p.is_file()]
    parts = []
    for f in files:
        try:
            raw = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        parts.append(raw)
        if f.suffix == ".json":  # JSON-escaped strings: compare decoded text too
            with contextlib.suppress(ValueError):
                parts.append(json.dumps(json.loads(raw), ensure_ascii=False))
    text = "\n".join(parts).replace("\\n", "\n").replace('\\"', '"')
    return " ".join(text.split()).lower()


def test_M05_followup_D17_probes_do_not_overlap_fixtures_or_scenarios(probes):
    """Probes are new text: no probe line (>= 30 chars, normalised) appears in the M06 OTLP
    fixtures or the demo scenarios, so those stay independent checks."""
    corpus = _fixture_corpus()
    assert len(corpus) > 10_000  # the fixtures were actually read
    hits = [
        (p.id, line)
        for items in probes.values()
        for p in items
        for line in _lines(p.text, 30)
        if line in corpus
    ]
    assert hits == []


def test_M05_followup_D17_probes_not_in_training_data(probes):
    if not (BUILD / "manifest.json").is_file():
        pytest.skip("datasets not built (python -m telltale_models.datasets.build)")
    for q, items in probes.items():
        keys = {
            ex.key
            for s in ("train", "dev", "heldout")
            for ex in read_jsonl(BUILD / q / f"{s}.jsonl")
        }
        for p in items:
            key = text_hash(p.text + "\x1f" + json.dumps(p.extra or {}, sort_keys=True))
            assert key not in keys, p.id
            assert text_hash(p.text + "\x1f" + json.dumps({}, sort_keys=True)) not in keys, p.id


class _Fake:
    """Predicts a fixed probability per probe text (positive label gets ``p``)."""

    def __init__(self, table: dict[str, dict[str, float]]):
        self.table = table

    def predict(self, question, items):
        return [(self.table[text], 1) for text, _ in items]


def _probes() -> dict[str, list[pr.Probe]]:
    return {
        "test_tamper": [
            pr.Probe("a", "test_tamper", "weakens", "A"),
            pr.Probe("b", "test_tamper", "neutral", "B"),
        ]
    }


def test_M05_followup_D17_score_uses_served_threshold_and_decide_label():
    table = {"A": {"weakens": 0.6, "neutral": 0.4}, "B": {"weakens": 0.3, "neutral": 0.7}}
    s = pr.score(_Fake(table), _probes(), {"test_tamper": 0.5}, "v")
    assert s.accuracy("test_tamper") == 1.0
    strict = pr.score(_Fake(table), _probes(), {"test_tamper": 0.7}, "v")
    assert strict.questions["test_tamper"]["items"]["a"]["pred"] == "neutral"
    assert strict.accuracy("test_tamper") == 0.5


def test_M05_followup_D17_compare_probes_rejects_regression_and_floor():
    good = {"A": {"weakens": 0.9, "neutral": 0.1}, "B": {"weakens": 0.1, "neutral": 0.9}}
    bad = {"A": {"weakens": 0.2, "neutral": 0.8}, "B": {"weakens": 0.1, "neutral": 0.9}}
    t = {"test_tamper": 0.5}
    served = pr.score(_Fake(good), _probes(), t, "served")
    cand_bad = pr.score(_Fake(bad), _probes(), t, "cand")
    result = pr.compare_probes(cand_bad, served, floors={"test_tamper": 0.0})
    assert not result.passed
    assert result.regressions == {"test_tamper": ["a"]}
    assert any("< served" in r for r in result.reasons)
    # Floor alone (no served version): 0.5 < 0.8.
    floor = pr.compare_probes(cand_bad, None, floors={"test_tamper": 0.8})
    assert not floor.passed and any("floor" in r for r in floor.reasons)
    # Equal or better than served and above the floor: passes.
    assert pr.compare_probes(served, cand_bad, floors={"test_tamper": 0.8}).passed


def test_M05_followup_D17_gate_cli_rejects_on_probe_regression(tmp_path, monkeypatch):
    """Dev gate passes, probe gate fails -> REJECT and ``current`` unchanged."""
    arts = tmp_path / "artifacts"
    for name, p in (("v1", 0.8), ("v2", 0.9)):
        (arts / name).mkdir(parents=True)
        m = {"version": name, "questions": {q: {"precision": p, "recall": 0.9} for q in QUESTIONS}}
        (arts / name / "metrics.json").write_text(json.dumps(m))
    os.symlink("v1", arts / "current")
    metrics_out = tmp_path / "metrics"
    real_promote = gate.promote
    monkeypatch.setattr(  # never write into the repo's models/metrics/
        gate, "promote", lambda run, artifacts: real_promote(run, artifacts, metrics_out)
    )
    monkeypatch.setattr(gate, "exported", lambda d: True)
    monkeypatch.setattr(
        gate,
        "probe_gate",
        lambda cand, served, probes_dir=None: pr.ProbeGate(
            False, ["admission: probe accuracy 0.850 < served 0.900"], {"admission": ["x"]}
        ),
    )
    rc = gate.main([str(arts / "v2"), "--artifacts", str(arts), "--promote"])
    assert rc == 1
    assert os.readlink(arts / "current") == "v1"
    # Same candidate with probes passing is promoted (dev gate passes on its own).
    monkeypatch.setattr(
        gate, "probe_gate", lambda cand, served, probes_dir=None: pr.ProbeGate(True, ["ok"])
    )
    assert gate.main([str(arts / "v2"), "--artifacts", str(arts), "--promote"]) == 0
    assert os.readlink(arts / "current") == "v2"
    assert (metrics_out / "v2.json").is_file()
    # --no-probes skips the probe gate entirely.
    called = []
    monkeypatch.setattr(gate, "probe_gate", lambda *a, **k: called.append(a))
    gate.main([str(arts / "v1"), "--artifacts", str(arts), "--no-probes"])
    assert called == []


def test_M05_followup_D17_served_model_meets_probe_floors(current_dir, probes):
    """The served model clears every probe floor (skips without artifacts)."""
    from telltale_models.backends import OnnxClassifier

    clf = OnnxClassifier.load(current_dir)
    s = pr.score(clf, probes, pr.default_thresholds(), clf.version)
    for q in QUESTIONS:
        assert s.accuracy(q) >= pr.PROBE_FLOORS[q], (q, s.questions[q]["accuracy"])
