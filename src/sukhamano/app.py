"""FastAPI webhook for the WhatsApp Cloud API.

  GET  /webhook          Meta's verification handshake
  POST /webhook          incoming messages from the elder or the family
  POST /checkin          send today's morning check-in (call from cron, or by hand in the demo)
  POST /silence          tell the agent the elder has not replied (normally a timer)
  POST /evening          send the family today's evening summary (call from cron)

Guardrails (D-039): with WHATSAPP_APP_SECRET set, a POST /webhook must carry Meta's
X-Hub-Signature-256. The three trigger endpoints need SUKHAMANO_ADMIN_TOKEN as a bearer token
when it is set; without it they only accept direct local calls, never ones through the tunnel.
With SCHEDULE_ENABLED=true the agent runs check-in, follow-up and evening summary itself (D-037).

Family commands on WhatsApp: "/simulate week", "/simulate family", "/simulate harness", "status" or "this week",
"prescription"; any other family text (on a shared phone: text starting with "?") is a question the model answers
with tools. A voice note from either side is transcribed here and handled like the same text typed (D-113); a
photo is read as a prescription and saved only after a Save tap (D-112).
"""

import hashlib
import hmac
import json
import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Request, Response

from . import llm, prescription, runtime, scheduler, whatsapp
from .graph import people
from .runtime import elder_thread, run, simulate_family, simulate_harness, simulate_week, today

log = logging.getLogger("sukhamano.app")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.getenv("SCHEDULE_ENABLED", "").lower() == "true":
        scheduler.start()
    yield


app = FastAPI(title="Sukhamano", lifespan=lifespan)


def signature_ok(body: bytes, header: str | None) -> bool:
    """Meta signs each webhook with the app secret: X-Hub-Signature-256: sha256=<hex hmac>."""
    secret = os.getenv("WHATSAPP_APP_SECRET")
    if not secret:
        return True  # not configured (local development)
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return bool(header) and hmac.compare_digest(expected, header)


def require_admin(request: Request) -> None:
    """Trigger endpoints: bearer token if configured, else direct local calls only (not via the tunnel)."""
    token = os.getenv("SUKHAMANO_ADMIN_TOKEN")
    if token:
        if not hmac.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}"):
            raise HTTPException(status_code=401)
    elif request.headers.get("cf-connecting-ip") or request.headers.get("x-forwarded-for"):
        raise HTTPException(status_code=403)


@app.get("/webhook")
def verify(request: Request) -> Response:
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == os.getenv("WHATSAPP_VERIFY_TOKEN"):
        return Response(q.get("hub.challenge", ""), media_type="text/plain")
    return Response(status_code=403)


@app.post("/webhook")
async def incoming(request: Request, background: BackgroundTasks) -> dict:
    raw = await request.body()
    if not signature_ok(raw, request.headers.get("x-hub-signature-256")):
        log.warning("rejected webhook with a bad or missing signature")
        raise HTTPException(status_code=403)
    body = json.loads(raw)
    for msg in whatsapp.parse_webhook(body):
        background.add_task(handle, msg)
    return {"ok": True}  # reply fast; Meta retries slow webhooks


FAMILY_COMMANDS = {"status", "this week", "approve_doctor", "family_handle"}


def handle(msg: dict) -> None:
    p, sender = people(), msg["from"]
    if sender not in (p["family_phone"], p["elder_phone"]):
        return
    if msg["kind"] in ("audio", "image"):
        try:
            data, mime = whatsapp.download_media(msg["media_id"])
        except Exception as e:  # a failed download is said, never silently dropped
            log.warning("media download failed: %s", e)
            whatsapp.send(sender, "Sorry, I couldn't open that file. Please send it again.")
            return
        if msg["kind"] == "image":
            runtime.handle_photo(sender, data, mime or msg.get("mime", ""))
            return
        heard = runtime.hear(sender, data)
        if heard is None:
            return  # nothing clear was heard: the reply already asked again; nothing is recorded
        msg = {**msg, "kind": "text", "text": heard}
    text = msg["text"].strip()
    answer = prescription.answer(text) if msg["kind"] == "button" or len(text) < 12 else None
    if answer and runtime.handle_rx_answer(sender, answer):
        return
    if text.lower() == "prescription":
        runtime.show_prescription(sender)
        return
    # A family question: "? did Amma take her tablet", or one that names the elder and ends with "?"
    # ("Did Amma take her BP tablet on Thursday?"); the elder does not refer to herself by name (D-043, D-060).
    question = text.startswith("?") or (text.endswith("?") and p["elder"].lower() in text.lower())
    is_command = text.lower().startswith("/simulate") or text.lower() in FAMILY_COMMANDS or question
    shared = p["family_phone"] == p["elder_phone"]  # one phone plays both roles (D-030)
    if msg["from"] == p["family_phone"] and (is_command or not shared):
        if text.lower().startswith("/simulate"):
            lowered = text.lower()
            target = (simulate_harness if "harness" in lowered else
                      simulate_family if "family" in lowered else simulate_week)
            threading.Thread(target=target, daemon=True).start()
            return
        free_text = text.lower() not in FAMILY_COMMANDS
        if free_text and llm.available():
            run({"kind": "family_question", "text": text.lstrip("? ").strip(), "day": today()}, elder_thread())
            return
        run({"kind": "family_reply", "text": text.lower(), "day": today()}, elder_thread())
    elif msg["from"] == p["elder_phone"]:
        run({"kind": msg["kind"], "text": text, "day": today()}, elder_thread())


@app.post("/checkin", dependencies=[Depends(require_admin)])
def checkin() -> dict:
    return run({"kind": "check_in", "text": "", "day": today()}, elder_thread())


@app.post("/evening", dependencies=[Depends(require_admin)])
def evening() -> dict:
    return run({"kind": "evening", "text": "", "day": today()}, elder_thread())


@app.post("/silence", dependencies=[Depends(require_admin)])
def silence() -> dict:
    return run({"kind": "silence", "text": "", "day": today()}, elder_thread())
