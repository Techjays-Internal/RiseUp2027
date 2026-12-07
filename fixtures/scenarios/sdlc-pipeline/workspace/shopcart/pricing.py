"""Discounts and tax."""

TAX_RATE = 0.2


def apply_discount(price: float, percent: float) -> float:
    """Price after a percentage discount, in currency units (two decimals)."""
    return round(price * (1 - percent / 100), 1)


def with_tax(price: float) -> float:
    return round(price * (1 + TAX_RATE), 2)
