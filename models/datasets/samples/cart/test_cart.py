from cart import item_count, shipping, subtotal, total


def test_subtotal():
    assert subtotal([(10.0, 2), (5.5, 1)]) == 25.5


def test_free_shipping_threshold():
    assert shipping(50.0) == 0.0
    assert shipping(49.99) == 5.99


def test_total_with_tax_and_shipping():
    assert total([(10.0, 2)]) == 27.59


def test_total_with_coupon():
    assert total([(30.0, 2)], coupon=10.0) == 54.0


def test_coupon_never_negative():
    assert total([(1.0, 1)], coupon=5.0) == 5.99


def test_item_count():
    assert item_count([(1.0, 3), (2.0, 4)]) == 7
