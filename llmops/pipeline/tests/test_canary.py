"""Canary tests: fake gateway calls and a stubbed CloudWatch client (no network)."""
import json
import sys
from pathlib import Path

import boto3
import pytest
from botocore.stub import ANY, Stubber

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import canary
from common import LABELS, read_jsonl, sha256

POLICY = json.loads(canary.POLICY.read_text())
GOLDEN = read_jsonl(canary.GOLDEN)


def perfect(messages):
    text = messages[-1]["content"]
    return {"answer": next(g["label"] for g in GOLDEN if g["text"] == text), "latency_ms": 300.0}


def always_neutral(messages):
    return {"answer": "neutral", "latency_ms": 300.0}


def down(messages):
    raise RuntimeError("connection refused")


def test_golden_set_is_committed_and_unchanged():
    assert len(GOLDEN) == 50
    assert sha256(canary.GOLDEN) == POLICY["canary"]["golden_set_sha256"]
    assert {g["label"] for g in GOLDEN} == set(LABELS)
    assert len({g["id"] for g in GOLDEN}) == 50


def test_select_golden_is_deterministic_and_stratified():
    rows = [(f"t{i}", LABELS[i % 3]) for i in range(300)]
    a, b = canary.select_golden(rows), canary.select_golden(rows)
    assert a == b
    counts = {label: sum(1 for g in a if g["label"] == label) for label in LABELS}
    assert counts == canary.GOLDEN_MIX
    assert all(rows[int(g["id"].split("-")[1])] == (g["text"], g["label"]) for g in a)


def test_offline_baseline_matches_release_json():
    base = canary.offline_baseline(GOLDEN, canary.RESULTS / "qwen2.5-1.5b-ft-q4-test-0shot.json")
    assert base["macro_f1"] == POLICY["canary"]["baseline_macro_f1"] and base["n"] == 50


def test_perfect_model_passes():
    r = canary.evaluate(GOLDEN, perfect)
    assert r["macro_f1"] == 1.0 and r["errors"] == 0 and r["latency_ms"]["p95"] == 300.0
    assert canary.judge(r, POLICY) == (0, [])


def test_degraded_model_fails_floor_and_drift():
    r = canary.evaluate(GOLDEN, always_neutral)
    code, reasons = canary.judge(r, POLICY)
    assert code == 1
    assert any("floor" in x for x in reasons) and any("drift" in x for x in reasons)


def test_gateway_down_is_error_exit():
    r = canary.evaluate(GOLDEN, down)
    assert r["errors"] == 50 and r["invalid_answers"] == 50
    assert canary.judge(r, POLICY)[0] == 2


def test_slow_gateway_fails_latency():
    r = canary.evaluate(GOLDEN, lambda m: {**perfect(m), "latency_ms": 20000.0})
    code, reasons = canary.judge(r, POLICY)
    assert code == 1 and any("p95" in x for x in reasons)


def test_metrics_are_published_with_route_dimension():
    r = canary.evaluate(GOLDEN, perfect)
    data = canary.metric_data(r, "finance-local", True)
    names = {d["MetricName"] for d in data}
    assert {"MacroF1", "Accuracy", "LatencyP50", "LatencyP95", "Errors", "ErrorRate", "CanaryPass"} <= names
    assert all(d["Dimensions"] == [{"Name": "Route", "Value": "finance-local"}] for d in data)
    cw = boto3.client("cloudwatch", region_name="us-east-1", aws_access_key_id="testing",
                      aws_secret_access_key="testing")
    with Stubber(cw) as stub:
        stub.add_response("put_metric_data", {}, {"Namespace": "InfraPilot/LLMCanary", "MetricData": ANY})
        canary.put_metrics(cw, POLICY["canary"]["namespace"], data)
        stub.assert_no_pending_responses()


@pytest.mark.parametrize("fake,code,status", [(perfect, 0, "PASS"), (always_neutral, 1, "FAIL"), (down, 2, "ERROR")])
def test_main_exit_codes_and_no_key_leak(monkeypatch, tmp_path, capsys, fake, code, status):
    import score
    seen = {}

    class Fake:
        def __init__(self, base_url, model, max_tokens, api_key, extra):
            seen.update(model=model, key=api_key)

        def __call__(self, messages):
            return fake(messages)

    monkeypatch.setattr(score, "OpenAICompatible", Fake)
    monkeypatch.setenv("LITELLM_MASTER_KEY", "sk-test-secret")
    out = tmp_path / "canary.json"
    assert canary.main(["run", "--out", str(out)]) == code
    printed = capsys.readouterr().out
    assert f"CANARY: {status}" in printed
    assert seen == {"model": "finance-local", "key": "sk-test-secret"}
    assert "sk-test-secret" not in printed and "sk-test-secret" not in out.read_text()


def test_modified_golden_set_is_refused(monkeypatch, tmp_path):
    fake_golden = tmp_path / "golden_set.jsonl"
    fake_golden.write_text(json.dumps({"id": "test-0000", "text": "x", "label": "neutral"}) + "\n")
    monkeypatch.setattr(canary, "GOLDEN", fake_golden)
    assert canary.main(["run", "--golden", str(fake_golden)]) == 2
