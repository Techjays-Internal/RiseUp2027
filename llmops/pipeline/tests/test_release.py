"""Release-gate tests: pure gate logic plus an end-to-end publish into a temporary image context."""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import publish_model
from publish_model import evaluate_gate, load_policy

POLICY = load_policy()
SHA = "ab" * 32
GOOD = {"split": "test", "shots": 0, "n": 500, "macro_f1": 0.858, "accuracy": 0.89, "invalid_answers": 0}


def failed(checks):
    return [c.name for c in checks if not c.passed]


def test_policy_values_are_sane():
    g = POLICY["release_gate"]
    assert 0.5 < g["floor"] < 1 and 0 <= g["max_regression"] < 0.05 and g["min_test_items"] >= 100
    assert POLICY["canary"]["namespace"] == "InfraPilot/LLMCanary"


def test_good_model_passes_first_release():
    checks = evaluate_gate(POLICY, GOOD, SHA, SHA, current_card=None)
    assert failed(checks) == []
    assert any("first release" in c.detail for c in checks)


def test_sha_mismatch_or_missing_record_fails():
    assert failed(evaluate_gate(POLICY, GOOD, SHA, "cd" * 32, None)) == ["artefact sha256"]
    assert failed(evaluate_gate(POLICY, GOOD, SHA, None, None)) == ["artefact sha256"]


def test_below_floor_fails():
    assert failed(evaluate_gate(POLICY, {**GOOD, "macro_f1": 0.79}, SHA, SHA, None)) == ["macro F1 floor"]


def test_regression_vs_published_card():
    card = {"test_macro_f1": 0.87, "sha256": "ff" * 32}
    assert failed(evaluate_gate(POLICY, {**GOOD, "macro_f1": 0.861}, SHA, SHA, card)) == []      # within 0.01
    assert failed(evaluate_gate(POLICY, {**GOOD, "macro_f1": 0.855}, SHA, SHA, card)) == ["no regression vs published card"]


def test_registry_comparison_only_when_asked():
    reg = {"test_macro_f1": 0.95}
    assert failed(evaluate_gate(POLICY, GOOD, SHA, SHA, None, reg, check_registry=False)) == []
    assert failed(evaluate_gate(POLICY, GOOD, SHA, SHA, None, reg, check_registry=True)) == ["no regression vs registry PRODUCTION"]


def test_partial_or_invalid_evaluation_fails():
    assert "full test evaluation" in failed(evaluate_gate(POLICY, {**GOOD, "n": 50}, SHA, SHA, None))
    assert "full test evaluation" in failed(evaluate_gate(POLICY, {**GOOD, "split": "valid"}, SHA, SHA, None))
    assert failed(evaluate_gate(POLICY, {**GOOD, "invalid_answers": 20}, SHA, SHA, None)) == ["invalid answers"]


def test_committed_model_passes_gate_against_committed_card():
    """The real score file + convert record + the card in the stack: re-publishing the same model passes."""
    root = Path(publish_model.__file__).resolve().parent.parent
    score = json.loads((root / "results" / "qwen2.5-1.5b-ft-q4-test-0shot.json").read_text())
    sha = json.loads((root / "results" / "convert-qwen2.5-1.5b.json").read_text())["files"]["qwen2.5-1.5b-q4_k_m.gguf"]["sha256"]
    card = json.loads((publish_model.DEFAULT_DEST / "model-card.json").read_text())
    assert failed(evaluate_gate(POLICY, score, sha, sha, card)) == []


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    data = b"fake gguf"
    sha = hashlib.sha256(data).hexdigest()
    results = tmp_path / "results"
    results.mkdir()
    gguf = tmp_path / "t-q4_k_m.gguf"
    gguf.write_bytes(data)
    (results / "convert-t.json").write_text(json.dumps({"files": {gguf.name: {"sha256": sha}}}))
    (results / "train-t.json").write_text(json.dumps({"base_model": "Qwen/Qwen2.5-1.5B-Instruct"}))
    monkeypatch.setattr(publish_model, "RESULTS", results)
    return tmp_path, gguf, sha, results


def test_publish_end_to_end(workspace, capsys):
    tmp, gguf, sha, results = workspace
    score = results / "s.json"
    score.write_text(json.dumps(GOOD))
    dest = tmp / "model"
    assert publish_model.main(["t", "--gguf", str(gguf), "--score", str(score), "--dest", str(dest)]) == 0
    assert (dest / "model.gguf").read_bytes() == gguf.read_bytes()
    assert (dest / "model.gguf.sha256").read_text() == f"{sha}  model.gguf\n"      # sha256sum -c format
    card = json.loads((dest / "model-card.json").read_text())
    assert card["sha256"] == sha and card["version"].endswith(sha[:8]) and card["release_gate"]["passed"]
    assert card["test_macro_f1"] == 0.858 and card["base_model"] == "Qwen/Qwen2.5-1.5B-Instruct"
    assert "RELEASE GATE: PASS" in capsys.readouterr().out


def test_publish_refuses_and_copies_nothing_on_fail(workspace, capsys):
    tmp, gguf, _, results = workspace
    score = results / "s.json"
    score.write_text(json.dumps({**GOOD, "macro_f1": 0.70}))
    dest = tmp / "model"
    assert publish_model.main(["t", "--gguf", str(gguf), "--score", str(score), "--dest", str(dest)]) == 1
    assert not dest.exists()
    out = capsys.readouterr().out
    assert "FAIL" in out and "RELEASE GATE: FAIL" in out


def test_gate_only_changes_nothing(workspace):
    tmp, gguf, _, results = workspace
    score = results / "s.json"
    score.write_text(json.dumps(GOOD))
    dest = tmp / "model"
    assert publish_model.main(["t", "--gguf", str(gguf), "--score", str(score), "--dest", str(dest), "--gate-only"]) == 0
    assert not dest.exists()
