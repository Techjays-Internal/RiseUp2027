TAX_RATE = 0.08
FREE_SHIPPING_OVER = 50.0
SHIPPING_FEE = 5.99


def subtotal(items):
    return round(sum(price * qty for price, qty in items), 2)


def shipping(amount):
    return 0.0 if amount >= FREE_SHIPPING_OVER else SHIPPING_FEE


def total(items, coupon=0.0):
    base = max(subtotal(items) - coupon, 0.0)
    return round(base * (1 + TAX_RATE) + shipping(base), 2)


def item_count(items):
    return sum(qty for _, qty in items)
