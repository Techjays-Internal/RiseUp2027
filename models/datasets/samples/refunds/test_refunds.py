from refunds import can_refund, refund_amount, refund_limit


def test_full_refund_within_window():
    assert refund_amount(120.0, 10) == 120.0


def test_opened_item_refund_is_reduced():
    assert refund_amount(100.0, 5, opened=True) == 80.0


def test_no_refund_after_window():
    assert refund_amount(100.0, 31) == 0.0
    assert refund_amount(100.0, 30) == 100.0


def test_refund_is_capped():
    assert refund_amount(900.0, 1) == 500.0


def test_refund_limit():
    assert refund_limit("gold") == 300.0
    assert refund_limit("unknown") == 50.0


def test_can_refund():
    assert can_refund(250.0, "gold") is True
    assert can_refund(250.0, "basic") is False
