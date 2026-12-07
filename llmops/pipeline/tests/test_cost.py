import json

import pytest

import cost


def test_default_self_hosted_hourly_cost_comes_from_the_price_table():
    h = cost.stack_hourly()
    p = cost.PRICES
    model = 2 * p["fargate_arm_vcpu_hour"] + 4 * p["fargate_arm_gb_hour"]
    gateway = 0.5 * p["fargate_arm_vcpu_hour"] + 1 * p["fargate_arm_gb_hour"]
    shared = gateway + p["alb_hour"] + p["alb_lcu_hour"] + p["nat_hour"] + 3 * p["public_ipv4_hour"]
    assert h["model"] == pytest.approx(model)
    assert h["full"] == pytest.approx(model + shared)
    assert pytest.approx(0.1893, abs=1e-4) == cost.SELF_HOSTED_USD_PER_HOUR


def test_self_cost_per_1k_adds_tasks_with_load():
    # capacity 1,000 requests/hour per task, $1/hour per task, $2/hour fixed
    assert cost.self_cost_per_1k(1000, 1000, 2.0, 1.0) == pytest.approx(3.0)       # 1 task: $3 for 1k requests
    assert cost.self_cost_per_1k(500, 1000, 2.0, 1.0) == pytest.approx(6.0)        # half load: double per request
    assert cost.self_cost_per_1k(1500, 1000, 0.0, 1.0) == pytest.approx(2 / 1.5)   # needs a second task


def test_break_even_rps():
    # $0.36/hour task vs $0.0001 per hosted request: 0.36 / (0.0001 * 3600) = 1 request/s
    assert cost.break_even_rps(0.36, 0.0001) == pytest.approx(1.0)


def test_hosted_cost_per_request_from_tokens_and_prices(tmp_path):
    prices = json.loads((cost.HERE / "prices.json").read_text())
    for key in cost.HOSTED:
        (tmp_path / f"{key}-test-0shot.json").write_text(json.dumps({
            "n": 10, "macro_f1": 0.5, "latency_ms": {"p50": 100.0},
            "tokens": {"input": 1_000_000, "output": 100_000}}))
    out = cost.hosted_cost_per_request(tmp_path)
    assert set(out) == set(cost.HOSTED)
    for key, h in out.items():
        expected = (prices[key]["input"] + 0.1 * prices[key]["output"]) / 10
        assert h["usd_per_request"] == pytest.approx(expected)
        assert h["label"] == cost.HOSTED[key]
