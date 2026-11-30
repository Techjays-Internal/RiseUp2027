import os

import requests

BASE_URL = os.getenv("PAYSURE_BASE_URL", "https://api.paysure.example")
PAYMENT_PATH = os.getenv("PAYSURE_PAYMENT_PATH")  # set per environment by ops


def renew(subscription):
    """Charge the monthly renewal for a subscription."""
    amount_minor = int(round(subscription.plan_price_inr * 100))
    url = f"{BASE_URL}/{PAYMENT_PATH}"
    resp = requests.post(
        url,
        json={
            "amount": amount_minor,
            "currency": "INR",
            "customer": subscription.customer_id,
        },
        headers={"Authorization": f"Bearer {os.getenv('PAYSURE_KEY', '')}"},
        timeout=10,
    )
    return resp.json()
