from datetime import date, timedelta

import pytest

from support_resolver.policy.rules import (
    AUTO_APPROVE_LIMIT,
    REFUND_WINDOW_DAYS,
    cancellation_eligibility,
    cancellation_needs_review,
    needs_approval,
    refund_amount,
    refund_eligibility,
    replacement_eligibility,
    replacement_value,
)

TODAY = date(2026, 12, 1)


def _order(status="delivered", delivered_days_ago=5, total=80.0):
    delivered = (TODAY - timedelta(days=delivered_days_ago)).isoformat() if status == "delivered" else None
    return {"id": "O-1", "status": status, "delivered_date": delivered, "total": total}


def test_constants():
    assert REFUND_WINDOW_DAYS == 30
    assert AUTO_APPROVE_LIMIT == 50.00


def test_refund_inside_window():
    e = refund_eligibility(_order(delivered_days_ago=29), prior_refunded=0.0, today=TODAY)
    assert e.eligible
    assert e.max_amount == 80.0


def test_refund_on_day_30_is_eligible():
    assert refund_eligibility(_order(delivered_days_ago=30), 0.0, TODAY).eligible


def test_refund_outside_window():
    e = refund_eligibility(_order(delivered_days_ago=31), prior_refunded=0.0, today=TODAY)
    assert not e.eligible
    assert "30 days" in e.reason
    assert e.max_amount == 0.0


@pytest.mark.parametrize("status", ["placed", "shipped", "cancelled"])
def test_refund_not_delivered(status):
    e = refund_eligibility(_order(status=status), prior_refunded=0.0, today=TODAY)
    assert not e.eligible


def test_double_refund_not_eligible():
    e = refund_eligibility(_order(total=80.0), prior_refunded=80.0, today=TODAY)
    assert not e.eligible
    assert e.max_amount == 0.0


def test_partial_prior_refund_reduces_max():
    e = refund_eligibility(_order(total=80.0), prior_refunded=30.0, today=TODAY)
    assert e.eligible
    assert e.max_amount == 50.0


ITEMS = [
    {"id": "I-1", "price": 20.0, "qty": 2},
    {"id": "I-2", "price": 15.5, "qty": 1},
]


def test_refund_amount_items_and_cap():
    assert refund_amount(ITEMS, None, order_total=55.5, prior_refunded=0.0) == 55.5
    assert refund_amount(ITEMS, ["I-2"], order_total=55.5, prior_refunded=0.0) == 15.5
    assert refund_amount(ITEMS, ["I-1"], order_total=55.5, prior_refunded=40.0) == 15.5


def test_refund_amount_unknown_item_raises():
    with pytest.raises(ValueError, match="I-9"):
        refund_amount(ITEMS, ["I-9"], order_total=55.5, prior_refunded=0.0)


def test_needs_approval_boundary():
    assert needs_approval(50.00) is False
    assert needs_approval(50.01) is True


def test_replacement_within_window():
    e = replacement_eligibility(_order(status="delivered", delivered_days_ago=10, total=40.0), TODAY)
    assert e.eligible and e.max_amount == 40.0


def test_replacement_outside_window():
    e = replacement_eligibility(_order(status="delivered", delivered_days_ago=31, total=40.0), TODAY)
    assert not e.eligible and "30 days" in e.reason


def test_replacement_not_delivered():
    assert not replacement_eligibility(_order(status="shipped", total=40.0), TODAY).eligible


def test_replacement_value_selected_items():
    items = [{"id": "I-1", "price": 18.0, "qty": 1}, {"id": "I-2", "price": 6.0, "qty": 2}]
    assert replacement_value(items, ["I-2"]) == 12.0
    assert replacement_value(items, None) == 30.0


def test_replacement_value_unknown_item():
    with pytest.raises(ValueError):
        replacement_value([{"id": "I-1", "price": 18.0, "qty": 1}], ["I-9"])


def test_cancellation_until_delivery():
    assert cancellation_eligibility(_order(status="placed", total=400.0)).eligible
    assert not cancellation_needs_review(_order(status="placed", total=400.0))
    shipped = cancellation_eligibility(_order(status="shipped", total=40.0))
    assert shipped.eligible and "approve" in shipped.reason
    assert cancellation_needs_review(_order(status="shipped", total=10.0))
    delivered = cancellation_eligibility(_order(status="delivered", total=40.0))
    assert not delivered.eligible and "refunded" in delivered.reason
    assert "already cancelled" in cancellation_eligibility(_order(status="cancelled", total=40.0)).reason
