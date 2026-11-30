"""Delivery: simulated riders + an AI tracker that spots delays and messages the customer."""
import random
import threading

import db
from llm import get_llm

PROMISED_MINUTES = 35
RIDERS = {"Koramangala": ["Arun", "Faisal"], "Indiranagar": ["Deepak", "Imran"],
          "HSR Layout": ["Suresh", "Kiran"], "Whitefield": ["Ravi", "Manoj"]}


def assign_rider(order_id: int):
    o = db.get_order(order_id)
    busy = {r["rider"] for r in db.rows("SELECT rider FROM deliveries WHERE status != 'delivered'")}
    free = [r for r in RIDERS[o["zone"]] if r not in busy] or RIDERS[o["zone"]]
    db.execute("INSERT OR REPLACE INTO deliveries (order_id, rider, zone, promised_minutes, status) "
               "VALUES (?,?,?,?, 'assigned')", (order_id, free[0], o["zone"], PROMISED_MINUTES))
    db.set_order_status(order_id, "out_for_delivery")


def advance(order_id: int) -> str:
    """Simulate the next rider update: assigned -> picked_up -> delivered."""
    d = db.get_order(order_id)["delivery"]
    if d["status"] == "assigned":
        db.execute("UPDATE deliveries SET status='picked_up', picked_up_at=? WHERE order_id=?", (db.now(), order_id))
        return "picked_up"
    if d["status"] == "picked_up":
        # Whitefield is far and short on riders, so it runs late (the same pattern as the seed data)
        actual = random.randint(50, 75) if d["zone"] == "Whitefield" else random.randint(22, 38)
        db.execute("UPDATE deliveries SET status='delivered', delivered_at=?, actual_minutes=? WHERE order_id=?",
                   (db.now(), actual, order_id))
        db.set_order_status(order_id, "delivered")
        if actual > d["promised_minutes"]:
            db.execute("UPDATE deliveries SET delay_note='writing' WHERE order_id=?", (order_id,))
            # the AI apology takes ~7s, so it is written in the background; the UI polls for it
            threading.Thread(target=track_delay, args=(order_id,), daemon=True).start()
        return "delivered"
    return d["status"]


def track_delay(order_id: int) -> str:
    """AI writes a short apology/update to the customer for a late delivery."""
    o = db.get_order(order_id)
    d = o["delivery"]
    try:
        msg = get_llm().invoke(
            f"Write a 2-sentence SMS from Spice Cloud Kitchen to {o['customer']}. Their order #{o['id']} to "
            f"{d['zone']} took {d['actual_minutes']} minutes against a promised {d['promised_minutes']}. "
            "Apologise sincerely, no excuses, offer 10% off the next order. Plain text only.").content
    except Exception:
        msg = "late"  # AI unavailable: the delivery is still marked late, just without a message
    db.execute("UPDATE deliveries SET delay_note=? WHERE order_id=?", (msg, order_id))
    return msg
