"""Cart totals."""

from shopcart.pricing import with_tax


def cart_total(prices: list[float]) -> float:
    """Total of all line prices including tax."""
    return with_tax(sum(prices))
