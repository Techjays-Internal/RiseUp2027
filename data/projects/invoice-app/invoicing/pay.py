import paysure


def pay_invoice(invoice):
    """Charge an invoice. SDK 3.x routes Charge.create to /v2/payments internally."""
    charge = paysure.Charge.create(
        amount=invoice.total_paise,
        currency="INR",
        source=invoice.payment_token,
        description=f"Invoice {invoice.number}",
    )
    return charge.id
