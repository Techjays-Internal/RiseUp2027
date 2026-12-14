REFUND_WINDOW_DAYS = 30
MAX_REFUND = 500.0


def refund_amount(price, days_since_purchase, opened=False):
    if days_since_purchase > REFUND_WINDOW_DAYS:
        return 0.0
    amount = price * (0.8 if opened else 1.0)
    return round(min(amount, MAX_REFUND), 2)


def refund_limit(customer_tier):
    limits = {"basic": 100.0, "gold": 300.0, "platinum": 500.0}
    return limits.get(customer_tier, 50.0)


def can_refund(price, customer_tier):
    return price <= refund_limit(customer_tier)
