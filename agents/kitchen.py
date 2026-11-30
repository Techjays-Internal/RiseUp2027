"""Kitchen: AI turns each new order into a prep ticket; staff mark it done."""
import db
from agents import delivery
from llm import get_llm

TICKET_PROMPT = """You write prep tickets for a busy cloud-kitchen line. Be terse, plain text, max 6 lines.
Format:
PRIORITY: <what to start first, based on the longest prep time>
STEPS: <short ordered list>
ALLERGENS: <allergens present, or none>
NOTES: <customer notes, or none>

Order #{id}:
{items}
Customer notes: {notes}
"""


def make_ticket(order: dict) -> str:
    menu = {m["name"]: m for m in db.get_menu()}
    items = "\n".join(
        f"- {i['qty']} x {i['name']} (prep {menu.get(i['name'], {}).get('prep_minutes', '?')} min, "
        f"allergens: {menu.get(i['name'], {}).get('allergens') or 'none'})"
        for i in order["items"])
    ticket = get_llm().invoke(TICKET_PROMPT.format(id=order["id"], items=items, notes=order["notes"] or "none")).content
    db.set_order_status(order["id"], "preparing", prep_ticket=ticket)
    return ticket


def mark_done(order_id: int):
    db.set_order_status(order_id, "ready", ready_at=db.now())
    delivery.assign_rider(order_id)
