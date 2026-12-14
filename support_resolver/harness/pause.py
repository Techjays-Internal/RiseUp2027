"""Pause a LangGraph run for human approval and build the command that resumes it.

A gated act tool calls interrupt(payload) (see tools/act.py). When the run comes back with interrupts
pending, record_pause stores one pending approval_requests row per interrupt, sends the customer a
holding reply from a template (not a model call) and traces the pause. resume_command turns the
reviewer's decisions into the Command that continues the same thread; the tool then checks the row
it is given and updates it.
"""

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from langgraph.types import Command, Interrupt

from support_resolver.tools import ToolContext, call_tool
from support_resolver.trace.tracer import Tracer

CLOSING = "We'll continue here as soon as it's decided."
NOUNS = {"refund": "refund", "replacement": "replacement", "cancel": "cancellation"}


@dataclass
class PendingApproval:
    interrupt_id: str
    approval_id: int
    payload: dict


def _describe(payload: dict) -> str:
    noun = NOUNS.get(payload["action"], payload["action"])
    if payload["action"] == "cancel":  # cancellations name the order only
        return f"your {noun} of order {payload['order_id']}"
    return f"your {noun} of ${payload['amount']:.2f} for order {payload['order_id']}"


def holding_reply(payloads: list[dict]) -> str:
    parts = [_describe(p) for p in payloads]
    listed = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    verb = "needs" if len(parts) == 1 else "need"
    return f"{listed[0].upper()}{listed[1:]} {verb} a quick review by a team member. {CLOSING}"


def record_pause(ctx: ToolContext, interrupts: list[Interrupt], tracer: Tracer) -> list[PendingApproval]:
    pending: list[PendingApproval] = []
    for it in interrupts:
        p = it.value
        # The stored amount must equal the payload's: the resumed tool refuses a row whose amount differs.
        cur = ctx.conn.execute(
            "INSERT INTO approval_requests (action, order_id, amount, decision, created_at) "
            "VALUES (?, ?, ?, 'pending', ?)",
            (p["action"], p["order_id"], p["amount"], ctx.now()),
        )
        ctx.conn.commit()
        ctx.actions.append({"type": "pending_approval", "action": p["action"], "order_id": p["order_id"],
                            "amount": p["amount"]})
        assert cur.lastrowid is not None  # set after a successful INSERT
        pending.append(PendingApproval(interrupt_id=it.id, approval_id=cur.lastrowid, payload=p))
    message = holding_reply([p.payload for p in pending])
    sent = call_tool("send_reply", {"message": message, "kind": "info"}, ctx)
    event = {"pending": [asdict(p) for p in pending], "holding_reply": message}
    if "error" in sent:
        event["holding_reply_error"] = sent["error"]
    tracer.event("paused", **event)
    return pending


def resume_command(pending: list[PendingApproval], decisions: dict[int, tuple[str, str | None]]) -> Command:
    missing = [p.approval_id for p in pending if p.approval_id not in decisions]
    if missing:
        raise ValueError(f"No decision for approval request(s) {', '.join(map(str, missing))}.")
    resume = {}
    for p in pending:
        decision, note = decisions[p.approval_id]
        resume[p.interrupt_id] = {"decision": decision, "approval_id": p.approval_id, "note": note}
    return Command(resume=resume)


def write_pause_file(path: Path, data: dict) -> None:
    """Persist what `support-resolver resume` needs: run id, thread, store db, customer and pending items."""
    Path(path).write_text(json.dumps(data, indent=2))


def read_pause_file(path: Path) -> dict:
    return json.loads(Path(path).read_text())
