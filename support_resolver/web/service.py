"""The web chat's service layer: customer turns, approval decisions, resume and the idle sweeper.

run_turn and resume are synchronous and are meant to run on worker threads (the API schedules them as
background tasks), so each call opens its own store connection and closes it when done. The one
SqliteSaver is shared (check_same_thread=False; LangGraph runs tools on worker threads anyway).
"""

import re
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

from langchain_core.language_models import BaseChatModel
from langgraph.checkpoint.sqlite import SqliteSaver

from support_resolver.agent.agent_langgraph import resume_langgraph, run_chat_turn
from support_resolver.agent.prompt import CHAT_SYSTEM_PROMPT
from support_resolver.config import Settings
from support_resolver.harness.pause import PendingApproval
from support_resolver.store.db import connect
from support_resolver.store.seed import build_db
from support_resolver.tools import make_context
from support_resolver.trace.tracer import Tracer
from support_resolver.web import appdb

DB_FILES = ("store.db", "app.db", "checkpoints.db")
MAX_CHARS = 2000
IDLE = timedelta(minutes=5)
SORRY = "Sorry, something went wrong on our side. Please try again."
PROCESSED = "Your request was processed, but I couldn't finish my reply. Ask me if anything is unclear."
CLOSED = "This chat was closed."
TEAM_NOTE = "Message from our support team: {note}"
RECAP_ENTRIES = 12  # the last entries of the earlier chat given to the agent
RECAP_CHARS = 240  # each entry is cut to this length


class Conflict(Exception):
    """The request clashes with the session's or approval's current state."""


def reset(data_dir: Path) -> None:
    """Delete the web app's three databases (and their WAL side files)."""
    for name in DB_FILES:
        for suffix in ("", "-wal", "-shm"):
            (Path(data_dir) / f"{name}{suffix}").unlink(missing_ok=True)


class ChatService:
    def __init__(self, data_dir: Path, settings: Settings,
                 model_factory: Callable[[], BaseChatModel | None] = lambda: None,
                 clock: Callable[[], datetime] = lambda: datetime.now(UTC).replace(tzinfo=None)):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.settings, self.model_factory, self.clock = settings, model_factory, clock
        self.store_path, self.app_path, self.checkpoint_path = (self.data_dir / n for n in DB_FILES)
        self.runs_dir = settings.runs_dir / "web"
        if not self.store_path.exists():
            build_db(self.store_path)
        appdb.init(self.app_path)
        self._cp_conn = sqlite3.connect(self.checkpoint_path, check_same_thread=False)
        self.checkpointer = SqliteSaver(self._cp_conn)

    def shutdown(self) -> None:
        self._cp_conn.close()

    def _now(self) -> str:
        return self.clock().isoformat(timespec="seconds")

    def customers(self) -> list[dict]:
        conn = connect(self.store_path)
        try:
            rows = conn.execute(
                "SELECT c.id, c.name, c.email, COUNT(o.id) AS order_count FROM customers c "
                "LEFT JOIN orders o ON o.customer_id = c.id GROUP BY c.id ORDER BY c.name, c.id")
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def orders(self, customer_id: str) -> list[dict]:
        """The customer's orders, newest first, with their lines, remedies so far and any open review.

        Read straight from the store, so a refund, replacement or cancellation shows up as soon as the
        agent's tool commits it.
        """
        conn = connect(self.store_path)
        try:
            orders = [dict(r) for r in conn.execute(
                "SELECT id, status, placed_date, shipped_date, delivered_date, total FROM orders "
                "WHERE customer_id=? ORDER BY placed_date DESC, id DESC", (customer_id,))]
            for o in orders:
                oid = o["id"]
                o["items"] = [dict(r) for r in conn.execute(
                    "SELECT id, name, price, qty FROM order_items WHERE order_id=? ORDER BY id", (oid,))]
                o["refunded"] = round(conn.execute(
                    "SELECT COALESCE(SUM(amount), 0) FROM refunds WHERE order_id=?", (oid,)).fetchone()[0], 2)
                o["replaced"] = conn.execute(
                    "SELECT COUNT(*) FROM replacements WHERE order_id=?", (oid,)).fetchone()[0]
                o["under_review"] = conn.execute(
                    "SELECT COUNT(*) FROM approval_requests WHERE order_id=? AND decision='pending'",
                    (oid,)).fetchone()[0] > 0
                ids = [r[0] for r in conn.execute("SELECT id FROM escalations WHERE order_id=?", (oid,))]
                o["escalation"] = appdb.escalation_status(self.app_path, ids) if ids else None
            return orders
        finally:
            conn.close()

    def post_message(self, session_id: str, text: str) -> int:
        if not text or not text.strip() or len(text) > MAX_CHARS:
            raise ValueError(f"message must be 1 to {MAX_CHARS} characters and not blank")
        # Claim first, so a message rejected with Conflict is never stored.
        if not appdb.claim_turn(self.app_path, session_id):
            raise Conflict("the session is busy, awaiting approval, closed or missing")
        return appdb.add_message(self.app_path, session_id, "customer", text, self._now())

    def recover(self) -> list[str]:
        """Repair what a killed server left behind; call once at startup, before serving requests.

        A session still busy lost its turn: unlock it (state active) and tell the customer. A run whose
        approvals were all decided but whose resume never posted a reply is returned, for the caller to
        resume."""
        self.backfill_escalations()
        for sid in appdb.busy_session_ids(self.app_path):
            appdb.finish_turn(self.app_path, sid, "active", self._now())
            appdb.add_message(self.app_path, sid, "agent", SORRY, self._now())
        return appdb.unresumed_runs(self.app_path)

    def run_turn(self, session_id: str) -> None:
        session = appdb.get_session(self.app_path, session_id)
        run_id = f"web-{session_id}-{session['turns']}"
        state = "active"
        ctx = None
        try:
            text = next(m["text"] for m in reversed(appdb.messages_after(self.app_path, session_id, 0))
                        if m["role"] == "customer")
            conn = connect(self.store_path)
            try:
                ctx = make_context(conn, session["customer_email"], None, tool_timeout_s=self.settings.tool_timeout_s)
                tracer = Tracer(run_id, self.runs_dir, model=self.settings.model)
                first = session["turns"] == 1
                earlier = self.recap(session["customer_id"], exclude=session_id) if first else None
                result = run_chat_turn(text, session["customer_email"], ctx, self.settings, tracer,
                                       checkpointer=self.checkpointer, thread_id=session["thread_id"],
                                       first_turn=first, model=self.model_factory(), earlier=earlier)
            finally:
                conn.close()
            state = self._record(session, result, run_id)
        except Exception:
            appdb.add_message(self.app_path, session_id, "agent", SORRY, self._now(), run_id=run_id)
        finally:
            self._note_escalations(session_id, ctx, run_id)
            appdb.finish_turn(self.app_path, session_id, state, self._now())

    def _record(self, session: dict, result, run_id: str, paused_run_id: str | None = None) -> str:
        """Store the agent's reply (or the sorry text) and any new approvals; return the next state."""
        sid, now = session["id"], self._now()
        if result.stop_reason in ("final", "paused") and result.reply:
            text = result.reply
        elif result.outcome in appdb.REMEDY_DONE:
            text = PROCESSED  # something was done: asking the customer to try again could repeat it
        else:
            text = SORRY
        appdb.add_message(self.app_path, sid, "agent", text, now, run_id=run_id, paused_run_id=paused_run_id)
        if result.stop_reason == "paused":
            for p in result.pending:
                appdb.add_approval(self.app_path, sid, run_id, session["thread_id"], p.approval_id,
                                   p.interrupt_id, p.payload, now)
        return appdb.state_after(result.outcome, result.stop_reason)

    def _note_escalations(self, session_id: str, ctx, run_id: str) -> None:
        """Route each escalation the run made to the admin page, linked to this chat. Runs even when the
        turn failed afterwards: the store row exists, so a person must still see it. Never raises, so
        the turn always finishes; a link lost here is picked up by backfill_escalations at startup."""
        try:
            for a in (ctx.actions if ctx is not None else []):
                if a.get("type") == "escalated" and a.get("escalation_id") is not None:
                    appdb.add_escalation(self.app_path, a["escalation_id"], session_id, run_id,
                                         a.get("order_id"), a.get("reason"), self._now())
        except Exception:
            pass

    def backfill_escalations(self) -> int:
        """Link store escalations made before this app tracked them (or while it was down) to the
        customer's latest chat, when the order says who the customer is. Returns how many were added."""
        linked = appdb.linked_store_escalation_ids(self.app_path)
        conn = connect(self.store_path)
        try:
            rows = [dict(r) for r in conn.execute(
                "SELECT e.id, e.order_id, e.reason, e.created_at, o.customer_id FROM escalations e "
                "LEFT JOIN orders o ON o.id = e.order_id ORDER BY e.id")]
        finally:
            conn.close()
        added = 0
        for r in rows:
            if r["id"] in linked:
                continue
            session = appdb.latest_session_for(self.app_path, r["customer_id"]) if r["customer_id"] else None
            added += appdb.add_escalation(self.app_path, r["id"], session["id"] if session else None, None,
                                          r["order_id"], r["reason"], r["created_at"])
        return added

    def history(self, customer_id: str) -> list[dict]:
        """The customer's closed chats, newest first, for the Earlier chats list."""
        return appdb.closed_sessions(self.app_path, customer_id)

    def recap(self, customer_id: str, exclude: str | None = None) -> str | None:
        """A short, factual recap of the customer's last closed chat for the agent: what each side said,
        review decisions and escalations, in order. Built from stored data, so no model call. None if
        the customer has no closed chat."""
        last = appdb.closed_sessions(self.app_path, customer_id, limit=1, exclude=exclude)
        if not last:
            return None
        sid = last[0]["id"]

        def cut(text) -> str:
            text = " ".join(re.sub(r"</?earlier_chat>", " ", str(text or "")).split())
            return text if len(text) <= RECAP_CHARS else text[:RECAP_CHARS - 3].rstrip() + "..."

        entries = []  # (time, order, line)
        for m in appdb.messages_after(self.app_path, sid, 0):
            if m["role"] == "system" and m["text"] == CLOSED:
                continue
            who = {"customer": "Customer", "agent": "Assistant"}.get(m["role"], "Support team")
            entries.append((m["created_at"] or "", 0, f"{who}: {cut(m['text'])}"))
        for a in appdb.session_approvals(self.app_path, sid):
            if a["status"] == "pending":
                continue
            p = a["payload"]
            line = f"Review: {p.get('action', 'request')} of ${p.get('amount') or 0:.2f} on {p.get('order_id')} {a['status']}"
            if a["note"]:
                line += f" (note: {cut(a['note'])})"
            entries.append((a["decided_at"] or "", 1, line))
        for e in appdb.session_escalations(self.app_path, sid):
            where = f" on {e['order_id']}" if e["order_id"] else ""
            state = "handled by the team" if e["status"] == "handled" else "still open with the team"
            entries.append((e["created_at"] or "", 1, f"Escalated to a person{where} ({state}): {cut(e['reason'])}"))
        entries.sort(key=lambda x: (x[0], x[1]))
        lines = [line for _, _, line in entries[-RECAP_ENTRIES:]]
        if not lines:
            return None
        started = (last[0]["created_at"] or "")[:16].replace("T", " ")
        skipped = len(entries) - len(lines)
        head = f"Last chat, started {started} UTC, now closed" + (f" (earliest {skipped} entries left out)" if skipped else "")
        return head + ":\n" + "\n".join(f"- {line}" for line in lines)

    def handle_escalation(self, row_id: int, note: str | None) -> dict:
        """Mark an escalation handled. A note is posted in the customer's chat if it is still open."""
        note = (note or "").strip() or None
        if note and len(note) > MAX_CHARS:
            raise ValueError(f"note must be at most {MAX_CHARS} characters")
        row = appdb.handle_escalation(self.app_path, row_id, note, self._now())
        if row is None:
            raise Conflict("escalation is missing or already handled")
        session = appdb.get_session(self.app_path, row["session_id"]) if row["session_id"] else None
        if note and session and session["state"] != "closed":
            appdb.add_message(self.app_path, session["id"], "system", TEAM_NOTE.format(note=note), self._now())
        return row

    def decide(self, approval_row_id: int, decision: str, note: str | None) -> str | None:
        if decision not in ("approve", "deny"):
            raise ValueError("decision must be 'approve' or 'deny'")
        row = appdb.decide_approval(self.app_path, approval_row_id, decision, note, self._now())
        if row is None:
            raise Conflict("approval is missing or already decided")
        return row["run_id"] if row["remaining"] == 0 else None

    def resume(self, run_id: str) -> None:
        rows = appdb.approvals_for_run(self.app_path, run_id)
        session = appdb.get_session(self.app_path, rows[0]["session_id"])
        seg_id, n = f"{run_id}-resume", 1
        while (self.runs_dir / f"{seg_id}.jsonl").exists():
            n += 1
            seg_id = f"{run_id}-resume-{n}"
        state = "active"
        ctx = None
        try:
            pending = [PendingApproval(r["interrupt_id"], r["approval_id"], r["payload"]) for r in rows]
            decisions = {r["approval_id"]: ("approve" if r["status"] == "approved" else "deny", r["note"])
                         for r in rows}
            conn = connect(self.store_path)
            try:
                ctx = make_context(conn, session["customer_email"], None, tool_timeout_s=self.settings.tool_timeout_s)
                tracer = Tracer(seg_id, self.runs_dir, model=self.settings.model)
                result = resume_langgraph(rows[0]["thread_id"], pending, decisions, ctx, self.settings, tracer,
                                          model=self.model_factory(), checkpointer=self.checkpointer,
                                          resumed_from=run_id, ticket={"from": session["customer_email"]},
                                          system_prompt=CHAT_SYSTEM_PROMPT)
            finally:
                conn.close()
            state = self._record(session, result, seg_id, paused_run_id=run_id)
        except Exception:
            appdb.add_message(self.app_path, session["id"], "agent", SORRY, self._now(),
                              run_id=seg_id, paused_run_id=run_id)
        finally:
            self._note_escalations(session["id"], ctx, seg_id)
            appdb.finish_turn(self.app_path, session["id"], state, self._now())

    def close(self, session_id: str) -> None:
        if not self._close(session_id):
            raise Conflict("only a resolved, idle chat can be closed")

    def _close(self, session_id: str) -> bool:
        """Close atomically, only if still resolved and idle; a turn claimed meanwhile keeps it open."""
        if not appdb.close_if_idle_resolved(self.app_path, session_id):
            return False
        appdb.add_message(self.app_path, session_id, "system", CLOSED, self._now())
        return True

    def sweep(self) -> int:
        cutoff = (self.clock() - IDLE).isoformat(timespec="seconds")
        return sum(self._close(s["id"]) for s in appdb.resolved_idle(self.app_path, cutoff))
