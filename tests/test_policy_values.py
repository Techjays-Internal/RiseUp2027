"""Policy values come from one data file (support_agent/policy_values.toml): same numbers as before,
a missing value fails loudly, and the rules really read the data."""

from datetime import date, timedelta

import pytest

from support_agent import policy_values
from support_agent.skills.billing import policy as billing
from support_agent.skills.cancel_modify import policy as cancel_modify
from support_agent.skills.delivery import policy as delivery
from support_agent.skills.returns import policy as returns
from support_agent.tools import guards

from .conftest import TODAY

EXPECTED = {  # the constants that used to be in code
    "platform": {"approval_limit_inr": 5000},
    "returns": {"unopened_window_days": 30, "opened_electronics_refund_days": 7, "clothing_exchange_days": 30,
                "clothing_refund_days": 15, "defect_cover_days": 365},
    "delivery": {"late_grace_days": 3, "not_received_window_days": 7},
    "cancel_modify": {"changeable_statuses": ["placed", "packed"], "pin_code_digits": 6},
    "billing": {"bank_reversal_days": 7, "refund_arrival_days": 7},
    "claims": {"max_recent_claims": 2},
}


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def test_every_value_is_the_same_number_as_before():
    loaded = policy_values.load()
    assert {k: v for k, v in loaded.items() if k != "version"} == EXPECTED
    assert loaded == policy_values.VALUES
    assert isinstance(policy_values.version(), str) and policy_values.version()
    assert guards.APPROVAL_LIMIT == returns.APPROVAL_LIMIT == 5000
    assert {s: set(keys) for s, keys in policy_values.REQUIRED.items()} == {s: set(v) for s, v in EXPECTED.items()}


def changed(tmp_path, old: str, new: str):
    """Load a temporary copy of the data file with one line changed."""
    text = policy_values.DATA_FILE.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    copy = tmp_path / "policy_values.toml"
    copy.write_text(text.replace(old, new), encoding="utf-8")
    return policy_values.load(copy)


@pytest.mark.parametrize("line, named", [
    ("approval_limit_inr = 5000", "platform.approval_limit_inr"),
    ("clothing_refund_days = 15", "returns.clothing_refund_days"),
    ("late_grace_days = 3", "delivery.late_grace_days"),
    ("pin_code_digits = 6", "cancel_modify.pin_code_digits"),
    ("refund_arrival_days = 7", "billing.refund_arrival_days"),
])
def test_missing_key_fails_with_a_clear_error(tmp_path, line, named):
    with pytest.raises(policy_values.PolicyValuesError) as e:
        changed(tmp_path, line, "")
    assert f"missing '{named}'" in str(e.value) and "policy_values.toml" in str(e.value)


def test_other_broken_files_fail_clearly(tmp_path):
    with pytest.raises(policy_values.PolicyValuesError, match="missing 'version'"):
        changed(tmp_path, 'version = "', 'old_version = "')
    with pytest.raises(policy_values.PolicyValuesError, match=r"missing the \[delivery\] section"):
        changed(tmp_path, "[delivery]", "[deliveries]")
    with pytest.raises(policy_values.PolicyValuesError, match="must be a whole number"):
        changed(tmp_path, "bank_reversal_days = 7", 'bank_reversal_days = "a week"')
    with pytest.raises(policy_values.PolicyValuesError, match="can't be read"):
        policy_values.load(tmp_path / "nowhere.toml")


def use(monkeypatch, tmp_path, old: str, new: str):
    monkeypatch.setattr(policy_values, "VALUES", changed(tmp_path, old, new))


def unopened(days: int, amount: int = 3999):
    return returns.evaluate(category="electronics", amount=amount, delivered_on=ago(days), opened=False,
                            in_stock=True, reason="changed_mind", today=TODAY)


def test_returns_windows_are_read_from_the_data(monkeypatch, tmp_path):
    assert unopened(10).allowed == ["refund", "exchange"]
    use(monkeypatch, tmp_path, "unopened_window_days = 30", "unopened_window_days = 9")
    d = unopened(10)
    assert d.allowed == [] and "9-day window" in d.explanation


def test_clothing_and_defect_windows_are_read_from_the_data(monkeypatch, tmp_path):
    clothing = dict(category="clothing", amount=1299, delivered_on=ago(12), opened=True, in_stock=True,
                    reason="wrong_size", today=TODAY)
    defect = dict(category="home", amount=1899, delivered_on=ago(90), opened=True, in_stock=True,
                  reason="defective", today=TODAY)
    assert returns.evaluate(**clothing).allowed == ["exchange", "refund"]
    assert returns.evaluate(**defect).allowed == ["exchange"]
    use(monkeypatch, tmp_path, "clothing_refund_days = 15", "clothing_refund_days = 11")
    assert returns.evaluate(**clothing).allowed == ["exchange"]
    use(monkeypatch, tmp_path, "clothing_exchange_days = 30", "clothing_exchange_days = 11")
    assert returns.evaluate(**clothing).allowed == ["refund"]  # refund back at 15, exchange now 11
    use(monkeypatch, tmp_path, "defect_cover_days = 365", "defect_cover_days = 60")
    assert returns.evaluate(**defect).allowed == []
    use(monkeypatch, tmp_path, "opened_electronics_refund_days = 7", "opened_electronics_refund_days = 5")
    assert returns.evaluate(category="electronics", amount=1499, delivered_on=ago(7), opened=True, in_stock=True,
                            reason="changed_mind", today=TODAY).allowed == []


def test_approval_limit_is_read_from_the_data(monkeypatch, tmp_path):
    assert not guards.needs_approval(3999) and not unopened(10).refund_needs_approval
    use(monkeypatch, tmp_path, "approval_limit_inr = 5000", "approval_limit_inr = 3000")
    assert guards.needs_approval(3999)
    d = unopened(10)
    assert d.refund_needs_approval and "Rs 3,000" in d.explanation


def test_delivery_values_are_read_from_the_data(monkeypatch, tmp_path):
    late = dict(issue="delayed", order_status="shipped", shipment={"eta": ago(3).isoformat(), "status": "in_transit"},
                delivered_on=None, today=TODAY)
    missing = dict(issue="not_received", order_status="delivered", shipment=None, delivered_on=ago(7), today=TODAY)
    assert not delivery.evaluate_issue(**late).allowed and delivery.evaluate_issue(**missing).allowed
    use(monkeypatch, tmp_path, "late_grace_days = 3", "late_grace_days = 2")
    assert delivery.evaluate_issue(**late).allowed
    use(monkeypatch, tmp_path, "not_received_window_days = 7", "not_received_window_days = 6")
    assert not delivery.evaluate_issue(**missing).allowed


def test_cancel_modify_values_are_read_from_the_data(monkeypatch, tmp_path):
    address = "27 Rose Garden Road, Kochi 682024"
    assert cancel_modify.can_cancel("packed").allowed and cancel_modify.can_change_address("placed", address).allowed
    use(monkeypatch, tmp_path, 'changeable_statuses = ["placed", "packed"]', 'changeable_statuses = ["placed"]')
    assert not cancel_modify.can_cancel("packed").allowed
    assert not cancel_modify.can_change_address("packed", address).allowed
    use(monkeypatch, tmp_path, "pin_code_digits = 6", "pin_code_digits = 5")
    d = cancel_modify.can_change_address("placed", address)
    assert not d.allowed and "5-digit" in d.explanation


def test_billing_values_are_read_from_the_data(monkeypatch, tmp_path):
    assert not billing.evaluate_failed_payment([ago(7)], TODAY).allowed
    assert billing.refund_eta(date(2026, 11, 29)) == date(2026, 12, 6)
    use(monkeypatch, tmp_path, "bank_reversal_days = 7", "bank_reversal_days = 6")
    assert billing.evaluate_failed_payment([ago(7)], TODAY).allowed
    use(monkeypatch, tmp_path, "refund_arrival_days = 7", "refund_arrival_days = 10")
    assert billing.refund_eta(date(2026, 11, 29)) == date(2026, 12, 9)
