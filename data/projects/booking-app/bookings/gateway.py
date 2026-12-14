import logging

import requests

logger = logging.getLogger(__name__)

HOTELPAY_URL = "https://pay.hotelpay.example/api/collect"


def collect(booking):
    """Collect payment for a booking via HotelPay."""
    logger.info("collecting payment for booking %s (amount %s paise)", booking.ref, booking.amount_paise)
    resp = requests.post(
        HOTELPAY_URL,
        json={"amount_paise": booking.amount_paise, "ref": booking.ref},
        timeout=10,
    )
    return resp.json()
