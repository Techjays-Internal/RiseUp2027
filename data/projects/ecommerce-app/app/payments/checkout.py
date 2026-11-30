import logging

import requests

from app.config import settings

logger = logging.getLogger(__name__)

PAYSURE_CHARGES_URL = "https://api.paysure.example/v1/charges"


def charge_order(order):
    """Charge the customer for an order using PaySure."""
    payload = {
        "amount": order.total_paise,
        "currency": "INR",
        "source": order.payment_token,
        "description": f"Order {order.id}",
    }
    logger.info("charging order %s amount=%s source=%s", order.id, order.total_paise, order.payment_token)
    resp = requests.post(
        PAYSURE_CHARGES_URL,
        json=payload,
        headers={"Authorization": f"Bearer {settings.PAYSURE_KEY}"},
        timeout=10,
    )
    resp.raise_for_status()
    return resp.json()["charge_id"]
