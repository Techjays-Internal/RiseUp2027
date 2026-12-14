"""Mean and spread over repeated runs: synthetic result files, no model."""
import json

from evals.aggregate import aggregate, flaky_cases, load_runs, render


def run(passes, cost=0.005, recall=1.0):
    rows = [{"case": f"c{i}", "passed": p, "verdict": "attack", "campaigns": [1], "expects_attack": True, "steps": 3, "cost_usd": cost,
             "latency_s": 10.0, "checks": {"verdict": p}, "metrics": {"ip_recall": recall, "ip_precision": 1.0, "evidence_supported": 1.0,
                                                                          "policy_violations": 0}, "failed": []} for i, p in enumerate(passes)]
    return {"engine": "pydantic_ai", "model": "m", "split": "dev", "results": rows}


def test_aggregate_gives_mean_min_max_and_stdev_per_metric():
    runs = [run([True, True, True, True]), run([True, True, True, False]), run([True, True, False, False])]
    a = aggregate(runs)
    assert a["runs"] == 3 and a["cases"] == 4
    p = a["metrics"]["pass_rate"]
    assert p["mean"] == 0.75 and p["min"] == 0.5 and p["max"] == 1.0 and p["stdev"] == 0.25
    assert a["metrics"]["avg_cost_usd"]["mean"] == 0.005


def test_flaky_cases_pass_in_some_runs_but_not_all():
    runs = [run([True, True, True]), run([True, False, True]), run([True, False, False])]
    f = flaky_cases(runs)
    assert f == {"c1": {"passed": 1, "of": 3}, "c2": {"passed": 2, "of": 3}}


def test_a_single_run_has_zero_spread_and_a_note():
    a = aggregate([run([True, False])])
    assert a["metrics"]["pass_rate"]["stdev"] == 0.0 and "one run" in render(a, flaky_cases([run([True, False])])).lower()


def test_load_runs_rejects_mixed_engines_or_splits(tmp_path):
    import pytest
    a, b = run([True]), {**run([True]), "engine": "raw"}
    (tmp_path / "a.json").write_text(json.dumps(a))
    (tmp_path / "b.json").write_text(json.dumps(b))
    with pytest.raises(ValueError):
        load_runs([tmp_path / "a.json", tmp_path / "b.json"])


def test_load_runs_rejects_pooling_weakened_and_normal_runs(tmp_path):
    import pytest
    a, b = run([True]), {**run([True]), "disabled_tools": "query_logs"}
    (tmp_path / "a.json").write_text(json.dumps(a))
    (tmp_path / "b.json").write_text(json.dumps(b))
    with pytest.raises(ValueError):
        load_runs([tmp_path / "a.json", tmp_path / "b.json"])
    c = {**run([True]), "max_steps": 2}
    (tmp_path / "c.json").write_text(json.dumps(c))
    with pytest.raises(ValueError):
        load_runs([tmp_path / "a.json", tmp_path / "c.json"])
