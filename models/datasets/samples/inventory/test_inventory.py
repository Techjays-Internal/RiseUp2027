import pytest
from inventory import is_low, reserve, restock


def test_reserve_reduces_stock():
    assert reserve(10, 3) == (7, True)


def test_reserve_insufficient_stock():
    assert reserve(2, 3) == (2, False)


def test_reserve_rejects_zero():
    with pytest.raises(ValueError):
        reserve(10, 0)


def test_restock_caps():
    assert restock(990, 20) == 1000
    assert restock(10, 5) == 15


def test_is_low():
    assert is_low(5) is True
    assert is_low(6) is False
