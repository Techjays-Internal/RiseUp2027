"""Web app backend: JSON API over the agents + serves the frontend in web/.

Run:  uvicorn server:app --port 8100      (subAPI gateway must be running)
"""
import os
import threading
import urllib.request
import uuid
from collections import Counter

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import db
from agents import delivery, kitchen
from agents.order_agent import build_order_agent, chat
from agents.review_agent import REPORT_PROMPT, ask, build_review_agent

if not os.path.exists(db.DB_PATH):
    from data.seed import seed
    seed()

app = FastAPI(title="Spice Cloud Kitchen")
WEB = os.path.join(os.path.dirname(__file__), "web")

sessions: dict[str, tuple] = {}          # session id -> (order agent, cart)
review = {"agent": None, "lock": threading.Lock(), "thread": "reviews"}


def ticket_in_background(order_id: int):
    """The kitchen ticket is written right after the order, so the kitchen page never waits on the AI."""
    def run():
        try:
            kitchen.make_ticket(db.get_order(order_id))
        except Exception as e:  # gateway down: kitchen still sees the order, just without the AI ticket
            db.execute("UPDATE orders SET prep_ticket=? WHERE id=?", (f"AI ticket unavailable ({e.__class__.__name__})", order_id))
    threading.Thread(target=run, daemon=True).start()


# ---------- customer ordering ----------
class ChatIn(BaseModel):
    session_id: str | None = None
    message: str


@app.post("/api/chat")
def api_chat(body: ChatIn):
    sid = body.session_id if body.session_id in sessions else str(uuid.uuid4())
    if sid not in sessions:
        sessions[sid] = build_order_agent()
    agent, cart = sessions[sid]
    before = db.rows("SELECT COALESCE(MAX(id), 0) m FROM orders")[0]["m"]
    try:
        reply = chat(agent, body.message[:1000], sid)
    except Exception as e:
        raise HTTPException(503, f"The AI is unavailable right now. Is the subAPI gateway running? ({e.__class__.__name__})")
    new = db.rows("SELECT id FROM orders WHERE id > ? ORDER BY id", (before,))
    for o in new:
        ticket_in_background(o["id"])
    return {"session_id": sid, "reply": reply, "cart": list(cart.values()),
            "order_id": new[-1]["id"] if new else None}


@app.get("/api/menu")
def api_menu():
    return db.get_menu()


@app.get("/api/orders/{order_id}")
def api_order(order_id: int):
    o = db.get_order(order_id)
    if not o:
        raise HTTPException(404, "No such order")
    return o


# ---------- kitchen ----------
@app.get("/api/kitchen")
def api_kitchen():
    return db.orders_by_status("placed", "preparing")


@app.post("/api/kitchen/{order_id}/done")
def api_done(order_id: int):
    kitchen.mark_done(order_id)
    return {"ok": True}


# ---------- delivery ----------
@app.get("/api/deliveries")
def api_deliveries():
    active = db.rows("""SELECT d.*, o.customer, o.address, o.total, o.created_at FROM deliveries d
                        JOIN orders o ON o.id = d.order_id WHERE d.status != 'delivered' ORDER BY d.order_id DESC""")
    recent = db.rows("""SELECT d.*, o.customer, o.phone, o.address, o.items, o.total, o.notes, o.channel, o.created_at, o.ready_at
                        FROM deliveries d JOIN orders o ON o.id = d.order_id
                        WHERE d.status = 'delivered' ORDER BY d.delivered_at DESC, d.order_id DESC LIMIT 12""")
    for r in recent:  # complaints / reviews about this order, shown in its dropdown
        r["reviews"] = db.rows("SELECT platform, rating, text, created_at FROM reviews WHERE order_id=? ORDER BY id", (r["order_id"],))
    zones = db.rows("""SELECT zone, COUNT(*) n, ROUND(AVG(actual_minutes), 0) avg_min,
                       ROUND(100.0 * SUM(actual_minutes > promised_minutes) / COUNT(*), 0) pct_late
                       FROM deliveries WHERE actual_minutes IS NOT NULL GROUP BY zone ORDER BY zone""")
    return {"active": active, "recent": recent, "zones": zones}


@app.post("/api/deliveries/{order_id}/advance")
def api_advance(order_id: int):
    return {"status": delivery.advance(order_id)}


# ---------- reviews ----------
@app.get("/api/reviews")
def api_reviews():
    reviews = db.rows("SELECT * FROM reviews ORDER BY created_at DESC")
    by_platform = db.rows("""SELECT platform, COUNT(*) n, ROUND(AVG(rating), 2) avg, SUM(rating <= 2) neg
                             FROM reviews GROUP BY platform ORDER BY n DESC""")
    per_day = Counter(r["created_at"][:10] for r in reviews if r["rating"] <= 2)
    days = sorted({r["created_at"][:10] for r in reviews})
    return {
        "total": len(reviews),
        "avg": round(sum(r["rating"] for r in reviews) / max(len(reviews), 1), 2),
        "negative": sum(r["rating"] <= 2 for r in reviews),
        "by_platform": by_platform,
        "negatives_per_day": [{"day": d, "n": per_day.get(d, 0)} for d in days],
        "reviews": reviews,
    }


class AskIn(BaseModel):
    message: str | None = None


@app.post("/api/reviews/ask")
def api_review_ask(body: AskIn):
    with review["lock"]:
        if review["agent"] is None:
            review["agent"] = build_review_agent()
        if not body.message:  # a new report starts a fresh conversation so it re-reads the latest reviews
            review["thread"] = str(uuid.uuid4())
        try:
            return {"reply": ask(review["agent"], (body.message or REPORT_PROMPT)[:2000], review["thread"])}
        except Exception as e:
            raise HTTPException(503, f"The AI is unavailable right now. Is the subAPI gateway running? ({e.__class__.__name__})")


@app.get("/api/action-items")
def api_action_items():
    return db.rows("SELECT * FROM action_items ORDER BY id DESC")


@app.get("/api/summary")
def api_summary():
    base = os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1").rsplit("/v1", 1)[0]
    try:
        urllib.request.urlopen(base + "/health", timeout=1.5)
        ai = True
    except Exception:
        ai = False
    return {
        "ai_online": ai,
        "in_kitchen": len(db.orders_by_status("placed", "preparing")),
        "on_road": db.rows("SELECT COUNT(*) n FROM deliveries WHERE status != 'delivered'")[0]["n"],
        "avg_rating": db.rows("SELECT ROUND(AVG(rating), 2) a FROM reviews")[0]["a"],
    }


# ---------- frontend ----------
app.mount("/static", StaticFiles(directory=WEB), name="static")


@app.get("/")
def index():
    return FileResponse(os.path.join(WEB, "index.html"))
