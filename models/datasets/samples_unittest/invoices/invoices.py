"""Invoice arithmetic (amounts in cents)."""


def line_total(unit_cents, qty):
    if qty < 0:
        raise ValueError("negative quantity")
    return unit_cents * qty


def invoice_total(lines, vat_percent=20):
    net = sum(line_total(u, q) for u, q in lines)
    return net + net * vat_percent // 100


def late_fee(total_cents, days_late):
    if days_late <= 0:
        return 0
    return min(total_cents // 10, 50 * days_late)


def status(paid_cents, total_cents):
    if paid_cents >= total_cents:
        return "paid"
    if paid_cents == 0:
        return "unpaid"
    return "partial"
