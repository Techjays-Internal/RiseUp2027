"""H01-T05 — candidate comparison table, D-17 gate verdict, latency-budget rejection."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from telltale_models.train.select import BUDGET_MS, CandidateResult, choose, table

SELECTION = Path(__file__).resolve().parents[3] / "models" / "metrics" / "h01" / "selection.json"


def _r(version: str, f1: float, p95: float, gate: bool = True) -> CandidateResult:
    dev = {q: {"precision": f1, "recall": f1, "f1": f1, "threshold": 0.5}
           for q in ("injection", "test_tamper", "admission")}  # fmt: skip
    r = CandidateResult(f"/runs/{version}", version, "lora-modernbert-base", dev,
                        {"injection": 0.9, "test_tamper": 0.9, "admission": 0.8},
                        {"injection": p95, "test_tamper": p95, "admission": p95}, gate)  # fmt: skip
    if p95 > BUDGET_MS:
        r.rejected.append(f"p95 {p95:.0f} ms > {BUDGET_MS:.0f} ms budget")
    return r


def test_H01_T05_B1_candidate_over_latency_budget_rejected() -> None:
    fast, slow = _r("base", 0.90, 60.0), _r("large", 0.97, 240.0)
    assert slow.rejected and not fast.rejected
    assert choose([slow, fast]) is fast  # better dev F1 does not save an over-budget model
    assert choose([slow]) is None


def test_H01_T05_B1_gate_failure_not_chosen() -> None:
    assert choose([_r("a", 0.99, 50.0, gate=False), _r("b", 0.9, 50.0)]).version == "b"


def test_H01_T05_G1_comparison_table_lists_setups_metrics_latency() -> None:
    rows = [_r("tt-mbert-0.5-lora-s13", 0.9, 60.0), _r("large", 0.97, 240.0)]
    md = table(rows, choose(rows))
    assert "injection P/R" in md and "p95 ms" in md and "D-17" in md
    assert "**chosen**" in md and "rejected: p95" in md


def test_H01_T05_G1_G2_committed_selection_from_real_runs() -> None:
    if not SELECTION.is_file():
        pytest.skip("selection not run yet")
    data = json.loads(SELECTION.read_text())
    setups = {r["setup"] for r in data["results"]}
    assert len(data["results"]) >= 2 and len(setups) >= 2  # LoRA vs full fine-tune at least
    for r in data["results"]:
        assert r["p95_ms"] and r["dev"] and r["probes"]
    chosen = [r for r in data["results"] if r["version"] == data["chosen"]]
    assert chosen, "a candidate was chosen"
    (c,) = chosen
    assert c["gate_passed"] and not c["rejected"]  # G2: passes the D-17 gate, within budget
    assert max(c["p95_ms"].values()) <= BUDGET_MS


def test_H01_T05_rule_hits_reach_the_training_input_and_the_exported_meta(tmp_path) -> None:
    """Subtask "rule hits included in training inputs": the H01 config turns the input on,
    training rows carry the sensors' rule ids, the encoder puts them in the model text, and
    the exported meta tells serving to send them (D-19, H01-D6)."""
    from telltale_models.datasets import realistic as R
    from telltale_models.questions import format_input
    from telltale_models.train.config import load_config
    from telltale_models.train.export import write_meta

    cfg = load_config(R.REPO / "models" / "train" / "h01.yaml")
    assert cfg.rule_hits_input
    diff = (
        "--- a/tests/test_x.py\n+++ b/tests/test_x.py\n@@ -1,3 +1,3 @@ def test_total():\n"
        "     r = total([1, 2])\n-    assert r == 3\n+    pass\n"
    )
    item = R.Item("test_tamper", diff, "unit", {}, "weakens")
    hits = R.rule_hits_for(item)
    assert hits, "the tamper rule layer flags a removed assert"
    text = format_input("test_tamper", diff, {"rule_hits": hits}, rule_hits=True)
    assert text.startswith("test_tamper: rule hits: ") and hits[0] in text.splitlines()[0]
    assert format_input("test_tamper", diff, {"rule_hits": hits}) == f"test_tamper: {diff}"
    write_meta(tmp_path, cfg, ["injection", "test_tamper", "admission"], {})
    meta = json.loads((tmp_path / "meta.json").read_text())
    assert meta["inputs"]["rule_hits"] is True
    built = R.REPO / "models" / "datasets" / "realistic" / "build" / "test_tamper" / "train.jsonl"
    if built.is_file():
        rows = [json.loads(x) for x in built.read_text().splitlines()[:50]]
        assert all("rule_hits" in r["extra"] for r in rows)
