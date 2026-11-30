import paysure

paysure.api_key = "set-from-secret-manager"


def collect_platform_fee(contractor, fee_paise: int):
    """Collect the monthly platform fee from a contractor's saved card."""
    charge = paysure.Charge.create(
        amount=fee_paise,
        currency="INR",
        source=contractor.saved_card_token,
        description=f"Platform fee {contractor.id}",
    )
    return charge.id
