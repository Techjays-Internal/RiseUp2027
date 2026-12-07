from standup_copilot.domain.entities.pricing import Pricing
from standup_copilot.domain.rules.budget import budget_error


def test_pricing_cost():
    assert Pricing(3.0, 15.0).cost(1_000_000, 100_000) == 4.5
    assert Pricing().cost(None, None) == 0.0


def test_budget_error_only_at_or_over_the_cap():
    assert budget_error({"cost_usd": 0.99}, 1.0) is None
    assert budget_error({"cost_usd": 1.0}, 1.0) == "cost budget reached: $1.0000 of $1.0000"
    assert budget_error({"cost_usd": 50.0}, None) is None
    assert budget_error({}, 0.1) is None
