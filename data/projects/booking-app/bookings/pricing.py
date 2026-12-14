from paysure.utils import format_inr  # formatting helper only

# NOTE: we migrated off PaySure v1/charges in 2025. Payments now go through
# the HotelPay gateway (see bookings/gateway.py). The SDK is kept only for
# its currency formatting helper.


def display_price(amount_paise: int) -> str:
    return format_inr(amount_paise)
