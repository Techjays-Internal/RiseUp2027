"""Send the final answer to the customer through the messaging webhook."""

import os

import requests

WEBHOOK_URL = os.environ.get("SUPPORT_WEBHOOK_URL", "https://hooks.example.com/support")


def notify_customer(customer_id: str, message: str) -> int:
    resp = requests.post(
        WEBHOOK_URL, json={"customer_id": customer_id, "message": message}, timeout=10
    )
    return resp.status_code
