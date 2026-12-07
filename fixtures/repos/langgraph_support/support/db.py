"""In-memory stand-in for the orders database."""

ORDERS = [
    {"order_id": "o-1", "customer_id": "c-42", "total": 31.5},
    {"order_id": "o-2", "customer_id": "c-42", "total": 12.0},
    {"order_id": "o-3", "customer_id": "c-7", "total": 99.0},
]
TICKETS = {"t-1": "My second order arrived broken, please refund it."}
REFUNDS: list[dict] = []
