LOW_STOCK = 5


def reserve(stock, qty):
    if qty <= 0:
        raise ValueError("qty must be positive")
    if qty > stock:
        return stock, False
    return stock - qty, True


def restock(stock, qty, cap=1000):
    return min(stock + qty, cap)


def is_low(stock):
    return stock <= LOW_STOCK
