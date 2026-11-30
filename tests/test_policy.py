"""Returns policy as code (support_agent/policy/rules.py)."""

from datetime import timedelta

import pytest

from support_agent.skills.returns.policy import APPROVAL_LIMIT, evaluate

from .conftest import TODAY


def ago(days: int):
    return TODAY - timedelta(days=days)


@pytest.mark.parametrize("kw, allowed, needs_approval", [
    # R2 unopened within 30 days
    (dict(category="electronics", amount=3999, delivered_on=ago(10), opened=False, in_stock=True, reason="changed_mind"), ["refund", "exchange"], False),
    (dict(category="electronics", amount=3999, delivered_on=ago(31), opened=False, in_stock=True, reason="changed_mind"), [], False),
    # R2 opened electronics: day 7 yes, day 8 no
    (dict(category="electronics", amount=1499, delivered_on=ago(7), opened=True, in_stock=True, reason="changed_mind"), ["refund"], False),
    (dict(category="electronics", amount=4499, delivered_on=ago(8), opened=True, in_stock=True, reason="changed_mind"), [], False),
    # R2 other opened items are not returnable
    (dict(category="home", amount=999, delivered_on=ago(2), opened=True, in_stock=True, reason="changed_mind"), [], False),
    # R3 clothing
    (dict(category="clothing", amount=1299, delivered_on=ago(12), opened=True, in_stock=True, reason="wrong_size"), ["exchange", "refund"], False),
    (dict(category="clothing", amount=2799, delivered_on=ago(20), opened=True, in_stock=True, reason="changed_mind"), [], False),
    (dict(category="clothing", amount=2799, delivered_on=ago(20), opened=True, in_stock=True, reason="wrong_size"), ["exchange"], False),
    (dict(category="clothing", amount=2799, delivered_on=ago(31), opened=True, in_stock=True, reason="wrong_size"), [], False),
    # R4 defects
    (dict(category="electronics", amount=2499, delivered_on=ago(19), opened=True, in_stock=True, reason="defective"), ["exchange"], False),
    (dict(category="home", amount=1899, delivered_on=ago(90), opened=True, in_stock=False, reason="defective"), ["refund"], False),
    (dict(category="home", amount=1899, delivered_on=ago(366), opened=True, in_stock=False, reason="defective"), [], False),
    # R5 approval over Rs 5,000
    (dict(category="home", amount=6499, delivered_on=ago(5), opened=False, in_stock=True, reason="changed_mind"), ["refund", "exchange"], True),
    (dict(category="home", amount=APPROVAL_LIMIT, delivered_on=ago(5), opened=False, in_stock=True, reason="changed_mind"), ["refund", "exchange"], False),
    # R6 not covered
    (dict(category="home", amount=999, delivered_on=ago(3), opened=False, in_stock=True, reason="not_delivered"), [], False),
    (dict(category="home", amount=999, delivered_on=ago(3), opened=False, in_stock=True, reason="other"), [], False),
])
def test_policy_rules(kw, allowed, needs_approval):
    d = evaluate(today=TODAY, **kw)
    assert sorted(d.allowed) == sorted(allowed)
    assert d.refund_needs_approval == needs_approval


def test_unknown_reason_is_explained():
    d = evaluate(category="home", amount=1, delivered_on=ago(1), opened=False, in_stock=True,
                 reason="bored", today=TODAY)
    assert d.allowed == [] and "Unknown reason" in d.explanation


def test_decision_lists_rule_ids_for_approval():
    d = evaluate(category="home", amount=6499, delivered_on=ago(5), opened=False, in_stock=True,
                 reason="changed_mind", today=TODAY)
    assert d.rule_ids == ["R2", "R5"]
    assert d.as_dict()["refund_needs_human_approval"] is True
