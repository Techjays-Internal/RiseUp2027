"""WhatsApp Cloud API: send messages and parse incoming webhooks.

With no WHATSAPP_TOKEN set, messages are printed instead of sent (dry run), so the whole
agent runs locally for development and for the fallback screen recording.
"""

import logging
import os

import httpx

log = logging.getLogger("sukhamano.whatsapp")
GRAPH_URL = "https://graph.facebook.com/v25.0/{phone_id}/messages"


def send(to: str, text: str, buttons: list[tuple[str, str]] | None = None) -> None:
    """Send a text, or a text with up to 3 reply buttons given as (id, title<=20 chars)."""
    if buttons:
        body = {
            "type": "interactive",
            "interactive": {
                "type": "button",
                "body": {"text": text},
                "action": {"buttons": [
                    {"type": "reply", "reply": {"id": bid, "title": title}} for bid, title in buttons
                ]},
            },
        }
    else:
        body = {"type": "text", "text": {"body": text}}
    payload = {"messaging_product": "whatsapp", "to": to, **body}

    token = os.getenv("WHATSAPP_TOKEN")
    if not token:
        shown = f" [{' | '.join(t for _, t in buttons)}]" if buttons else ""
        print(f"  -> {to}: {text}{shown}", flush=True)
        return
    r = httpx.post(
        GRAPH_URL.format(phone_id=os.environ["WHATSAPP_PHONE_NUMBER_ID"]),
        headers={"Authorization": f"Bearer {token}"},
        json=payload,
        timeout=15,
    )
    if r.status_code >= 400:
        log.error("WhatsApp send failed %s: %s", r.status_code, r.text)


def parse_webhook(body: dict) -> list[dict]:
    """Return incoming messages as [{from, kind: 'text'|'button', text}]."""
    out = []
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in change.get("value", {}).get("messages", []):
                sender = msg.get("from", "")
                if msg.get("type") == "text":
                    out.append({"from": sender, "kind": "text", "text": msg["text"]["body"]})
                elif msg.get("type") == "interactive":
                    reply = msg["interactive"].get("button_reply", {})
                    out.append({"from": sender, "kind": "button", "text": reply.get("id", "")})
    return out
