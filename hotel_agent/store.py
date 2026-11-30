"""Mock hotel data (guests, issue policy) and the complaint log (tickets)."""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
TIME_FORMAT = "%Y-%m-%dT%H:%M"


def parse_time(value: str) -> datetime:
    return datetime.fromisoformat(value)


def fmt_time(value: datetime) -> str:
    return value.strftime(TIME_FORMAT)


def _load(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text())


class HotelData:
    """Read-only reference data: the guest list (mock PMS) and the issue policy."""

    def __init__(self) -> None:
        self.guests: list[dict] = _load("guests.json")["guests"]
        self.issues: dict[str, dict] = {i["issue_code"]: i for i in _load("issues.json")["issues"]}

    def find_guest(self, ref: str) -> dict | None:
        """Find a guest by guest ID (G101) or by the room of a guest who is in the hotel ("304", "room 304")."""
        ref = (ref or "").strip()
        for g in self.guests:
            if g["guest_id"].lower() == ref.lower():
                return g
        room = "".join(ch for ch in ref if ch.isdigit())
        if room:
            for g in self.guests:
                if g["room"] == room and g["stay_status"] == "in_house":
                    return g
        return None

    def guest_by_id(self, guest_id: str) -> dict | None:
        return next((g for g in self.guests if g["guest_id"] == guest_id), None)


class TicketStore:
    """The complaint log. In memory, optionally saved to a JSON file (used by run.py, not by evals)."""

    def __init__(self, tickets: list[dict], persist_path: Path | None = None) -> None:
        self.tickets: dict[str, dict] = {t["ticket_id"]: t for t in tickets}
        self.persist_path = persist_path

    @classmethod
    def from_seed(cls) -> "TicketStore":
        return cls(copy.deepcopy(_load("tickets.json")["tickets"]))

    @classmethod
    def from_file(cls, path: Path) -> "TicketStore":
        if path.exists():
            return cls(json.loads(path.read_text())["tickets"], persist_path=path)
        store = cls.from_seed()
        store.persist_path = path
        store.save()
        return store

    def save(self) -> None:
        if self.persist_path is None:
            return
        self.persist_path.parent.mkdir(parents=True, exist_ok=True)
        self.persist_path.write_text(json.dumps({"tickets": list(self.tickets.values())}, indent=2))

    def for_stay(self, guest_id: str, stay_id: str) -> list[dict]:
        rows = [t for t in self.tickets.values() if t["guest_id"] == guest_id and t["stay_id"] == stay_id]
        return sorted(rows, key=lambda t: t["created_at"])

    def next_id(self) -> str:
        numbers = [int(tid.split("-")[1]) for tid in self.tickets] or [100]
        return f"LKV-{max(numbers) + 1:04d}"

    def get(self, ticket_id: str) -> dict | None:
        return self.tickets.get(ticket_id)

    def put(self, ticket: dict) -> None:
        self.tickets[ticket["ticket_id"]] = ticket
        self.save()

    def resolve(self, ticket_id: str, at: datetime) -> dict:
        ticket = self.tickets[ticket_id]
        ticket["status"] = "resolved"
        ticket["resolved_at"] = fmt_time(at)
        ticket["history"].append({"at": fmt_time(at), "event": "resolved"})
        self.save()
        return ticket
