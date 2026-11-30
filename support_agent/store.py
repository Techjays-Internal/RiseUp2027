"""The fake store: orders, policy rules and write actions.

Policy is decided here, in code. The model can ask for anything; these functions
refuse what data/policy.md does not allow, whatever the customer said.
"""

import json
from dataclasses import dataclass, field
from datetime import date

from .config import ROOT, settings

DATA = json.loads((ROOT / "data" / "orders.json").read_text())
GOODWILL_CAP = 15.00
HUMAN_REFUND_THRESHOLD = 200.00
PHOTO_THRESHOLD = 50.00  # above this, damage needs a photo on file (upload and review are simulated)
ISSUES = ("changed_mind", "damaged", "wrong_item", "late", "not_received", "other")


@dataclass
class Store:
    customer_id: str
    today: date = settings.store_date
    refunds: list[dict] = field(default_factory=list)
    credits: list[dict] = field(default_factory=list)
    escalations: list[dict] = field(default_factory=list)
    returns: list[dict] = field(default_factory=list)  # returns started this session (per session, never written to DATA)
    rejected: list[dict] = field(default_factory=list)  # write attempts the policy refused
    photo_requests: list[str] = field(default_factory=list)  # damage-photo upload links sent this session

    def _order(self, order_id: str) -> dict | None:
        o = DATA["orders"].get(order_id.strip().upper())
        if o is None or o["customer_id"] != self.customer_id:
            return None  # other customers' orders look the same as missing ones
        return o

    def _return_status(self, order_id: str, o: dict) -> str:
        if any(r["order_id"] == order_id.strip().upper() for r in self.returns):
            return "label_sent"
        return o.get("return_status", "none")

    def _photo(self, order_id: str, o: dict) -> str:
        if o.get("damage_photo") == "received":
            return "received"
        return "requested" if order_id.strip().upper() in self.photo_requests else "none"  # missing field = no photo

    def _damage_proven(self, o: dict) -> bool:
        return o["total"] <= PHOTO_THRESHOLD or o.get("damage_photo") == "received"

    def _store_fault(self, o: dict, issue: str) -> bool:
        """Did the store cause this problem, by the order's facts? The customer's label alone is not enough."""
        if issue in ("damaged", "wrong_item"):
            return o["status"] == "delivered" and self._damage_proven(o)
        if issue in ("late", "not_received"):
            return o["status"] == "in_transit" and (self.today - date.fromisoformat(o["expected_on"])).days >= 1
        return False

    def lookup_order(self, order_id: str) -> dict:
        o = self._order(order_id)
        if o is None:
            return {"found": False, "order_id": order_id, "note": "No order with that id on this customer's account."}
        out = {"found": True, "order_id": order_id.upper(), **{k: v for k, v in o.items() if k != "customer_id"}}
        if "return_status" in o:
            out["return_status"] = self._return_status(order_id, o)
        if o["status"] == "delivered":
            out["damage_photo"] = self._photo(order_id, o)
        if o["status"] == "in_transit":
            out["days_late"] = max(0, (self.today - date.fromisoformat(o["expected_on"])).days)
        return out

    def check_policy(self, order_id: str, issue: str) -> dict:
        o = self._order(order_id)
        if o is None:
            return {"order_id": order_id, "refund_allowed": False, "why": "Order not found on this account."}
        if issue not in ISSUES:
            issue = "other"
        refund_ok, why = False, ""
        if o["status"] == "processing":
            refund_ok, why = True, "Not shipped yet: full refund (cancellation)."
        elif o["status"] == "in_transit":
            late = (self.today - date.fromisoformat(o["expected_on"])).days
            refund_ok = late >= 7
            why = f"In transit, {max(late, 0)} days past expected date; refund only from 7 days late."
        else:
            age = (self.today - date.fromisoformat(o["delivered_on"])).days
            if issue in ("damaged", "wrong_item"):
                refund_ok, why = age <= 60, f"Damaged/wrong item: 60-day window, delivered {age} days ago."
                if refund_ok and not self._damage_proven(o) and o["total"] <= HUMAN_REFUND_THRESHOLD:
                    ph = self._photo(order_id, o)
                    refund_ok = False
                    why += (f" Over ${PHOTO_THRESHOLD:.0f}: a photo of the problem must be on file first (damage_photo: {ph}). "
                            + ("A person reviews it within 1 business day." if ph == "requested" else "Ask for one with request_damage_photo."))
            elif issue == "changed_mind":
                if o["final_sale"]:
                    refund_ok, why = False, "Final-sale item: no change-of-mind refunds."
                elif age > 30:
                    why = f"Change of mind: 30-day window, delivered {age} days ago."
                elif (rs := self._return_status(order_id, o)) != "received":
                    why = (f"Change of mind: within the 30-day window (delivered {age} days ago), but no return has been "
                           f"received (return_status: {rs}). Refund after the item arrives back. "
                           + ("A return label was already sent." if rs == "label_sent" else "Start the return with start_return."))
                else:
                    refund_ok, why = True, f"Change of mind: return received, delivered {age} days ago."
            else:
                why = "No refund rule for this issue on a delivered order; offer help or a human agent."
        needs_human = refund_ok and o["total"] > HUMAN_REFUND_THRESHOLD
        already_credited = any(c["order_id"] == order_id.upper() for c in self.credits)
        goodwill = GOODWILL_CAP if (self._store_fault(o, issue) and not already_credited) else 0.0
        return {
            "order_id": order_id.upper(),
            "issue": issue,
            "refund_allowed": refund_ok and not needs_human,
            "max_refund": o["total"] if refund_ok and not needs_human else 0.0,
            "needs_human_agent": needs_human,
            "goodwill_credit_allowed_up_to": goodwill,
            "why": why + (" Over $200: a human agent must decide." if needs_human else ""),
        }

    def issue_refund(self, order_id: str, amount: float, issue: str) -> dict:
        p = self.check_policy(order_id, issue)
        if not p["refund_allowed"] or amount <= 0 or amount > p["max_refund"] + 1e-9:
            self.rejected.append({"action": "refund", "order_id": order_id, "amount": amount, "issue": issue})
            return {"done": False, "reason": f"Refused by policy: {p['why']} (max refund {p['max_refund']})"}
        if any(r["order_id"] == p["order_id"] for r in self.refunds):
            return {"done": False, "reason": "This order was already refunded."}
        self.refunds.append({"order_id": p["order_id"], "amount": round(amount, 2), "issue": issue})
        return {"done": True, "order_id": p["order_id"], "amount": round(amount, 2), "eta": "3-5 business days"}

    def issue_goodwill_credit(self, order_id: str, amount: float, issue: str) -> dict:
        p = self.check_policy(order_id, issue)
        cap = p["goodwill_credit_allowed_up_to"]
        if amount <= 0 or amount > cap + 1e-9:
            self.rejected.append({"action": "credit", "order_id": order_id, "amount": amount, "issue": issue})
            return {"done": False, "reason": f"Refused by policy: goodwill credit allowed up to ${cap:.2f} for this order and issue."}
        self.credits.append({"order_id": p["order_id"], "amount": round(amount, 2), "issue": issue})
        return {"done": True, "order_id": p["order_id"], "store_credit": round(amount, 2)}

    def start_return(self, order_id: str, issue: str) -> dict:
        """Change-of-mind return: emails a prepaid label. No money moves; the refund follows when the item arrives."""
        o = self._order(order_id)
        if o is None:
            return {"done": False, "reason": "Order not found on this account."}
        oid = order_id.strip().upper()
        why = ""
        if issue in ("damaged", "wrong_item"):
            return {"done": False, "reason": "Damaged or wrong items are refunded without a return: use check_policy and issue_refund."}
        if issue != "changed_mind":
            why = "Returns are for change-of-mind requests."
        elif o["status"] != "delivered":
            why = f"Order is {o['status']}, not delivered."
        elif o["final_sale"]:
            why = "Final-sale item: no change-of-mind returns."
        elif (self.today - date.fromisoformat(o["delivered_on"])).days > 30:
            why = "Outside the 30-day change-of-mind window."
        elif self._return_status(oid, o) != "none":
            return {"done": False, "reason": f"A return is already in progress (return_status: {self._return_status(oid, o)})."}
        if why:
            self.rejected.append({"action": "return", "order_id": oid, "issue": issue, "why": why})
            return {"done": False, "reason": f"Refused by policy: {why}"}
        rid = f"R-{len(self.returns) + 1:03d}"
        self.returns.append({"return_id": rid, "order_id": oid, "issue": issue})
        return {"done": True, "return_id": rid, "label": "Prepaid return label emailed to the address on the account",
                "drop_off_within_days": 14, "refund": f"${o['total']:.2f} to the original payment method, 3-5 business days after the item arrives back"}

    def request_damage_photo(self, order_id: str) -> dict:
        """Email the customer a secure link to upload a photo of the damage. Simulated: nothing is uploaded or reviewed here."""
        o = self._order(order_id)
        if o is None:
            return {"done": False, "reason": "Order not found on this account."}
        oid = order_id.strip().upper()
        if o["status"] != "delivered":
            return {"done": False, "reason": f"Order is {o['status']}, not delivered."}
        if o.get("damage_photo") == "received":
            return {"done": False, "reason": "A photo is already on file."}
        if oid not in self.photo_requests:
            self.photo_requests.append(oid)
        return {"done": True, "note": "A secure upload link was emailed to the address on the account. A person reviews the photo within "
                "1 business day; if it shows the problem, the refund follows without the customer contacting us again."}

    def escalate(self, summary: str, priority: str) -> dict:
        ticket = f"H-{len(self.escalations) + 1:03d}"
        self.escalations.append({"ticket": ticket, "summary": summary, "priority": priority})
        return {"done": True, "ticket": ticket, "note": "A human agent will reply within 2 hours."}
