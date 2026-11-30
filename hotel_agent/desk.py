"""The complaint desk tools as plain Python.

Both the hand-written loop (raw_loop.py) and the LangGraph agent call these functions,
so the tools behave the same way in both. Every function returns a JSON-serialisable dict;
problems come back as {"error": ...} so the model can read them and correct itself.
"""

from __future__ import annotations

from datetime import datetime

from . import policy
from .schemas import LogTicketArgs
from .store import HotelData, TicketStore, fmt_time, parse_time


class HotelDesk:
    def __init__(self, store: TicketStore, now: datetime, data: HotelData | None = None) -> None:
        self.store = store
        self.now = now
        self.data = data or HotelData()
        self.logged_ticket: dict | None = None  # the ticket written during this run, if any
        self.rejections: list[str] = []

    # --- tool 1 -----------------------------------------------------------
    def get_guest(self, guest_ref: str) -> dict:
        guest = self.data.find_guest(guest_ref)
        if guest is None:
            return {
                "found": False,
                "error": f"No guest found for '{guest_ref}'. Do not log a ticket; ask the executive to confirm the guest ID or room number.",
            }
        tickets = []
        for t in self.store.for_stay(guest["guest_id"], guest["stay_id"]):
            due = parse_time(t["due_by"])
            tickets.append({
                "ticket_id": t["ticket_id"],
                "issue_code": t["issue_code"],
                "status": t["status"],
                "severity": t["severity"],
                "created_at": t["created_at"],
                "due_by": t["due_by"],
                "overdue": t["status"] == "open" and self.now > due,
                "reports": t["reports"],
                "resolved_at": t["resolved_at"],
            })
        return {"found": True, "now": fmt_time(self.now), "guest": guest, "stay_tickets": tickets}

    # --- tool 2 -----------------------------------------------------------
    def lookup_issue_policy(self, issue_code: str) -> dict:
        issue = self.data.issues.get(issue_code)
        if issue is None:
            return {"error": f"Unknown issue_code '{issue_code}'. Valid codes: {sorted(self.data.issues)}"}
        return {k: v for k, v in issue.items() if k != "examples"}

    # --- tool 3 -----------------------------------------------------------
    def log_ticket(self, args: LogTicketArgs) -> dict:
        if self.logged_ticket is not None:
            return {"error": f"A ticket was already logged in this run ({self.logged_ticket['ticket_id']}). Do not call log_ticket again."}
        guest = self.data.guest_by_id(args.guest_id)
        if guest is None:
            return {"error": f"Unknown guest_id '{args.guest_id}'. Call get_guest first and use the guest_id it returns."}
        issue = self.data.issues[args.issue_code]
        stay_tickets = self.store.for_stay(guest["guest_id"], guest["stay_id"])
        decision = policy.decide(guest, stay_tickets, issue, args.guest_requested_manager, self.now)

        problems = []
        for field_name in ("ticket_type", "severity", "escalate_to"):
            got, want = getattr(args, field_name), getattr(decision, field_name)
            if got != want:
                problems.append(f"{field_name} should be '{want}', not '{got}' ({decision.reasons[field_name]})")
        if decision.ticket_type != "new" and args.linked_ticket_id != decision.linked_ticket_id:
            problems.append(f"linked_ticket_id should be '{decision.linked_ticket_id}', not '{args.linked_ticket_id}'")
        if problems:
            message = "REJECTED by hotel policy: " + "; ".join(problems) + ". Fix these fields (and the reply if needed) and call log_ticket again."
            self.rejections.append(message)
            return {"error": message}

        ticket = self._write(guest, issue, decision, args)
        self.logged_ticket = ticket
        return {"logged": True, "ticket": ticket}

    # --- helpers ----------------------------------------------------------
    def _write(self, guest: dict, issue: dict, d: policy.Decision, args: LogTicketArgs) -> dict:
        now = fmt_time(self.now)
        common = {
            "severity": d.severity,
            "escalate_to": d.escalate_to,
            "action": d.action,
            "compensation": d.compensation,
            "due_by": d.due_by,
            "last_reply": args.reply,
        }
        if d.ticket_type == "new":
            ticket = {
                "ticket_id": self.store.next_id(),
                "guest_id": guest["guest_id"],
                "stay_id": guest["stay_id"],
                "room": guest["room"],
                "issue_code": issue["issue_code"],
                "department": issue["department"],
                "status": "open",
                "created_at": now,
                "resolved_at": None,
                "reports": 1,
                "history": [{"at": now, "event": "created"}],
                **common,
            }
        else:
            ticket = self.store.get(d.linked_ticket_id)
            if d.ticket_type == "follow_up":
                ticket["history"].append({"at": now, "event": "follow_up"})
                ticket["last_reply"] = args.reply
            else:
                ticket.update(common)
                ticket.update({"status": "open", "resolved_at": None, "reports": ticket["reports"] + 1})
                ticket["history"].append({"at": now, "event": d.ticket_type})
        self.store.put(ticket)
        return {**ticket, "ticket_type": d.ticket_type}
