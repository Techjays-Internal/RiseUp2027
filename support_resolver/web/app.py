"""The web chat app: a FastAPI JSON API, an SSE stream per session, the HTML pages, and the
`support-resolver-web` command.

Customers sign in by picking a store customer; the choice lives in the `customer_id` cookie. Agent
turns and resumes run as background tasks (FastAPI runs sync callables in its threadpool), so the
POST returns 202 at once and the page follows the session's event stream.
"""

import argparse
import asyncio
import contextlib
import json
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from support_resolver.store import TODAY as STORE_TODAY
from support_resolver.store.db import connect
from support_resolver.web import appdb
from support_resolver.web.events import session_stream
from support_resolver.web.service import ChatService, Conflict, reset

STATIC = Path(__file__).with_name("static")
COOKIE = "customer_id"
NOT_FOUND = "session not found"
TOTAL_KEYS = ("prompt_tokens", "completion_tokens", "cost_usd", "model_calls", "tool_calls", "latency_ms")


class SigninIn(BaseModel):
    customer_id: str


class MessageIn(BaseModel):
    text: str


class DecisionIn(BaseModel):
    decision: str
    note: str | None = None


class HandleIn(BaseModel):
    note: str | None = None


def _service(request: Request) -> ChatService:
    return request.app.state.service


def owned(request: Request, sid: str) -> dict:
    """The session if it belongs to the signed-in customer; otherwise 404, the same as a missing one."""
    session = appdb.get_session(_service(request).app_path, sid)
    if session is None or session["customer_id"] != request.cookies.get(COOKIE):
        raise HTTPException(404, NOT_FOUND)
    return session


def _existing(request: Request, sid: str) -> dict:
    session = appdb.get_session(_service(request).app_path, sid)
    if session is None:
        raise HTTPException(404, NOT_FOUND)
    return session


def _session_view(service: ChatService, session: dict) -> dict:
    return {"session": session, "messages": appdb.messages_after(service.app_path, session["id"], 0)}


def _read_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _trace(service: ChatService, sid: str, mid: int) -> dict:
    """The message's trace: the paused segment first (when it has one), then its own run."""
    found = [m for m in appdb.messages_after(service.app_path, sid, mid - 1) if m["id"] == mid]
    if not found or not found[0]["run_id"]:
        raise HTTPException(404, "trace not found")
    msg = found[0]
    run_ids = [r for r in (msg["paused_run_id"], msg["run_id"]) if r]
    segments = [{"run_id": r, "events": _read_events(service.runs_dir / f"{r}.jsonl")} for r in run_ids]
    totals: dict = {k: 0 for k in TOTAL_KEYS}
    for seg in segments:
        end = next((e for e in reversed(seg["events"]) if e["type"] == "run_end"), None)
        for k in TOTAL_KEYS:
            value = (end or {}).get("totals", {}).get(k, 0)
            # An unknown cost in any segment makes the total unknown.
            totals[k] = None if value is None or totals[k] is None else totals[k] + value
    if totals["cost_usd"] is not None:
        totals["cost_usd"] = round(totals["cost_usd"], 6)
    return {"segments": segments, "totals": totals}


def _enrich(service: ChatService, queue: dict) -> dict:
    """Add each pending item's customer, order lines, prior refunds and replacements, and recent chat."""
    conn = connect(service.store_path)
    try:
        for item in queue["pending"]:
            order_id = item["payload"].get("order_id")
            session = appdb.get_session(service.app_path, item["session_id"]) or {}
            item["customer_email"] = session.get("customer_email")
            name = conn.execute("SELECT name FROM customers WHERE id=?", (session.get("customer_id"),)).fetchone()
            item["customer_name"] = name["name"] if name else None

            def rows(sql: str, order_id=order_id) -> list[dict]:
                return [dict(r) for r in conn.execute(sql, (order_id,))]

            item["items"] = rows("SELECT id, sku, name, price, qty FROM order_items WHERE order_id=? ORDER BY id")
            item["prior_remedies"] = {
                "refunds": rows("SELECT id, amount, item_ids, created_at FROM refunds WHERE order_id=? ORDER BY id"),
                "replacements": rows(
                    "SELECT id, value, item_ids, created_at FROM replacements WHERE order_id=? ORDER BY id"),
            }
            item["recent_messages"] = appdb.messages_after(service.app_path, item["session_id"], 0)[-4:]
    finally:
        conn.close()
    return queue


def _enrich_escalations(service: ChatService, data: dict) -> dict:
    """Add each escalation's customer, order summary, chat state and recent messages."""
    conn = connect(service.store_path)
    try:
        for item in data["open"] + data["handled"]:
            session = appdb.get_session(service.app_path, item["session_id"]) if item["session_id"] else None
            order = None
            if item["order_id"]:
                row = conn.execute("SELECT id, customer_id, status, total, placed_date, delivered_date FROM orders "
                                   "WHERE id=?", (item["order_id"],)).fetchone()
                order = dict(row) if row else None
            customer_id = (session or {}).get("customer_id") or (order or {}).get("customer_id")
            cust = conn.execute("SELECT name, email FROM customers WHERE id=?", (customer_id,)).fetchone()
            item["customer_name"] = cust["name"] if cust else None
            item["customer_email"] = cust["email"] if cust else (session or {}).get("customer_email")
            item["session_state"] = (session or {}).get("state")
            if order:
                order["items"] = [dict(r) for r in conn.execute(
                    "SELECT id, name, price, qty FROM order_items WHERE order_id=? ORDER BY id", (order["id"],))]
            item["order"] = order
            item["recent_messages"] = (appdb.messages_after(service.app_path, session["id"], 0)[-4:]
                                       if session and item["status"] == "open" else [])
    finally:
        conn.close()
    return data


def _page(name: str) -> FileResponse:
    path = STATIC / f"{name}.html"
    if not path.exists():
        raise HTTPException(404, "page not found")
    return FileResponse(path)


def create_app(service: ChatService, *, sweep_every_s: float = 30.0) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async def sweeper():
            while True:
                await asyncio.sleep(sweep_every_s)
                with contextlib.suppress(Exception):  # one failed sweep must not stop the next
                    await asyncio.to_thread(service.sweep)

        # Resumes a previous run of the server decided but never finished: run them on worker threads so
        # startup does not wait for the model. The list keeps the tasks referenced while the app runs;
        # threads cannot be cancelled, so a resume still running at shutdown finishes or fails on its own.
        resumes = [asyncio.create_task(asyncio.to_thread(service.resume, run_id)) for run_id in service.recover()]
        task = asyncio.create_task(sweeper())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
            service.shutdown()

    app = FastAPI(title="Support resolver chat", lifespan=lifespan)
    app.state.service = service

    @app.exception_handler(Conflict)
    async def conflict(_request: Request, exc: Conflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    # Customer API

    @app.get("/api/customers")
    def customers():
        return service.customers()

    @app.post("/api/signin")
    def signin(body: SigninIn, response: Response):
        if not any(c["id"] == body.customer_id for c in service.customers()):
            raise HTTPException(404, "customer not found")
        response.set_cookie(COOKIE, body.customer_id, httponly=True, samesite="lax")
        return {"customer_id": body.customer_id}

    @app.get("/api/orders")
    def orders(request: Request):
        """The signed-in customer's order history. Never another customer's: there is no id parameter."""
        cid = request.cookies.get(COOKIE)
        if not cid or not any(c["id"] == cid for c in service.customers()):
            raise HTTPException(401, "sign in first")
        return {"today": STORE_TODAY.isoformat(), "orders": service.orders(cid)}

    @app.get("/api/history")
    def history(request: Request):
        """The signed-in customer's closed chats. Each one opens with GET /api/sessions/{id}, which
        already checks ownership."""
        cid = request.cookies.get(COOKIE)
        if not cid or not any(c["id"] == cid for c in service.customers()):
            raise HTTPException(401, "sign in first")
        return service.history(cid)

    @app.post("/api/sessions")
    def open_session(request: Request):
        cid = request.cookies.get(COOKIE)
        customer = next((c for c in service.customers() if c["id"] == cid), None) if cid else None
        if customer is None:
            raise HTTPException(401, "sign in first")
        return appdb.open_session_for(service.app_path, customer["id"], customer["email"], service._now())

    @app.get("/api/sessions/{sid}")
    def get_session(sid: str, request: Request):
        return _session_view(service, owned(request, sid))

    @app.post("/api/sessions/{sid}/messages", status_code=202)
    def post_message(sid: str, body: MessageIn, request: Request, tasks: BackgroundTasks):
        owned(request, sid)
        try:
            message_id = service.post_message(sid, body.text)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        tasks.add_task(service.run_turn, sid)
        return {"message_id": message_id}

    @app.post("/api/sessions/{sid}/close")
    def close_session(sid: str, request: Request):
        owned(request, sid)
        service.close(sid)
        return {"state": "closed"}

    @app.get("/api/sessions/{sid}/events")
    def events(sid: str, request: Request, after: int = 0):
        owned(request, sid)
        return StreamingResponse(session_stream(service, sid, after), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache"})

    @app.get("/api/sessions/{sid}/messages/{mid}/trace")
    def trace(sid: str, mid: int, request: Request):
        owned(request, sid)
        return _trace(service, sid, mid)

    # Admin API (no cookie: local reviewer)

    @app.get("/api/admin/approvals")
    def approvals():
        return _enrich(service, appdb.queue(service.app_path))

    @app.post("/api/admin/approvals/{row_id}", status_code=202)
    def decide(row_id: int, body: DecisionIn, tasks: BackgroundTasks):
        try:  # synchronous, so a double click gets 409 at once
            run_id = service.decide(row_id, body.decision, body.note)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        if run_id:
            tasks.add_task(service.resume, run_id)
        return {"resuming": run_id}

    @app.get("/api/admin/escalations")
    def escalations():
        return _enrich_escalations(service, appdb.escalation_queue(service.app_path))

    @app.post("/api/admin/escalations/{row_id}")
    def handle_escalation(row_id: int, body: HandleIn):
        try:
            return service.handle_escalation(row_id, body.note)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e

    @app.get("/api/admin/sessions/{sid}")
    def admin_session(sid: str, request: Request):
        return _session_view(service, _existing(request, sid))

    @app.get("/api/admin/sessions/{sid}/messages/{mid}/trace")
    def admin_trace(sid: str, mid: int, request: Request):
        _existing(request, sid)
        return _trace(service, sid, mid)

    # Pages

    @app.get("/")
    def index_page():
        return _page("index")

    @app.get("/chat/{sid}")
    def chat_page(sid: str):
        return _page("chat")

    @app.get("/admin/approvals")
    def approvals_page():
        return _page("approvals")

    @app.get("/admin/sessions/{sid}")
    def admin_session_page(sid: str):
        return _page("chat")

    STATIC.mkdir(exist_ok=True)
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main(argv=None) -> None:
    import uvicorn

    from support_resolver.config import load_settings

    parser = argparse.ArgumentParser(prog="support-resolver-web", description="Run the local web chat app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--reset", action="store_true", help="delete the web app's databases first")
    args = parser.parse_args(argv)
    data_dir = Path("data/web")
    if args.reset:
        reset(data_dir)
    service = ChatService(data_dir, load_settings())
    uvicorn.run(create_app(service), host=args.host, port=args.port,
                timeout_graceful_shutdown=2)  # Ctrl+C must not wait on an open SSE stream
