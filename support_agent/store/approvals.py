"""Human approval of money-out actions (platform rule P2). Staff decide asynchronously; the agent only
ever submits. Used by the API (/api/approvals) and readable by any skill (e.g. billing's refund status)."""

from __future__ import annotations

from pathlib import Path

from .database import connect

DECISIONS = {"approve": "approved", "reject": "rejected"}

_SELECT = """SELECT a.id, a.order_id, a.customer_id, c.name AS customer_name, a.skill, a.action, a.status,
                    a.amount, a.reason, a.note, a.created_at, a.decided_at, a.decided_by, a.decision_note
             FROM actions a LEFT JOIN customers c ON c.id = a.customer_id"""


class ApprovalError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


def list_approvals(db_path: Path, status: str = "pending_approval") -> list[dict]:
    with connect(db_path) as conn:
        return [dict(r) for r in conn.execute(f"{_SELECT} WHERE a.status = ? ORDER BY a.id", (status,))]


def decide(db_path: Path, action_id: int, decision: str, reviewer: str, note: str = "") -> dict:
    if decision not in DECISIONS:
        raise ApprovalError(422, f"decision must be one of {sorted(DECISIONS)}")
    with connect(db_path) as conn:
        row = conn.execute(f"{_SELECT} WHERE a.id = ?", (action_id,)).fetchone()
        if row is None:
            raise ApprovalError(404, f"No action {action_id}")
        if row["status"] != "pending_approval":
            raise ApprovalError(409, _not_pending(action_id, row["status"]))
        # Conditional on still being pending: of two reviewers deciding at once, only one update lands.
        done = conn.execute("UPDATE actions SET status = ?, decided_at = datetime('now'), decided_by = ?, "
                            "decision_note = ? WHERE id = ? AND status = 'pending_approval'",
                            (DECISIONS[decision], reviewer, note, action_id))
        after = dict(conn.execute(f"{_SELECT} WHERE a.id = ?", (action_id,)).fetchone())
        if done.rowcount != 1:  # another reviewer decided between our read and our update
            raise ApprovalError(409, _not_pending(action_id, after["status"]))
        return after


def _not_pending(action_id: int, status: str) -> str:
    return f"Action {action_id} is '{status}', not waiting for approval"
