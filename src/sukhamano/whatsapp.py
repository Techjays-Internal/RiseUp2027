"""WhatsApp Cloud API: send messages and parse incoming webhooks.

With no WHATSAPP_TOKEN set, messages are printed instead of sent (dry run), so the whole
agent runs locally for development and for the fallback screen recording.

A send has a 15 s timeout and is retried up to MAX_RETRIES times on a timeout, a connection error,
429 or 5xx, waiting Retry-After (seconds) or 1 s, 2 s, capped at MAX_WAIT. Any other 4xx is not
retried. send() returns True on success (or dry run) and False on failure; a failed send is a trace
line with step "send". A timed-out request may have reached Meta, so a retry can, rarely, deliver a
message twice: for a check-in app a duplicate is better than a lost alert.
"""

import logging
import os
import time

import httpx

from . import trace

log = logging.getLogger("sukhamano.whatsapp")
GRAPH_URL = "https://graph.facebook.com/v25.0/{phone_id}/messages"
TIMEOUT_S = 15
MAX_RETRIES = 2
MAX_WAIT = 10.0  # seconds: cap on any one pause, even if Retry-After asks for more
sleep = time.sleep  # patched in tests


def _wait(header: str | None, attempt: int) -> float:
    try:
        wait = float(header) if header is not None else 2.0 ** attempt
    except ValueError:  # an HTTP-date: not worth parsing for a pause this short
        wait = 2.0 ** attempt
    return min(max(wait, 0.0), MAX_WAIT)


def send(to: str, text: str, buttons: list[tuple[str, str]] | None = None) -> bool:
    """Send a text, or a text with up to 3 reply buttons given as (id, title<=20 chars).
    Returns whether it was sent (a dry run counts as sent)."""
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
        return True
    url = GRAPH_URL.format(phone_id=os.environ["WHATSAPP_PHONE_NUMBER_ID"])
    for attempt in range(MAX_RETRIES + 1):
        retry_after = None
        try:
            r = httpx.post(url, headers={"Authorization": f"Bearer {token}"}, json=payload, timeout=TIMEOUT_S)
        except httpx.TransportError as e:  # timeouts and connection errors
            status, detail = None, type(e).__name__
        else:
            if r.status_code < 400:
                return True
            status, detail, retry_after = r.status_code, r.text[:200], r.headers.get("retry-after")
            if status != 429 and status < 500:
                break  # a client error: sending the same request again will fail the same way
        if attempt == MAX_RETRIES:
            break
        wait = _wait(retry_after, attempt)
        trace.write("retry", "whatsapp_send", attempt=attempt + 1, status=status, detail=detail, wait_s=wait)
        sleep(wait)
    trace.write("send", "whatsapp_failed", to=to, status=status, detail=detail, attempts=attempt + 1)
    log.error("WhatsApp send failed after %d attempt(s) %s: %s", attempt + 1, status, detail)
    return False


def parse_webhook(body: dict) -> list[dict]:
    """Return incoming messages as [{from, kind: 'text'|'button'|'audio'|'image', text}]; a voice note or
    photo also has media_id and mime (the file itself is fetched later with download_media)."""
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
                elif msg.get("type") in ("audio", "image"):
                    media = msg[msg["type"]]
                    out.append({"from": sender, "kind": msg["type"], "text": media.get("caption", ""),
                                "media_id": media.get("id", ""), "mime": media.get("mime_type", "")})
    return out


MEDIA_URL = "https://graph.facebook.com/v25.0/{media_id}"
MAX_MEDIA_BYTES = 16 * 1024 * 1024  # WhatsApp's own limit for audio; photos are smaller


def download_media(media_id: str) -> tuple[bytes, str]:
    """Fetch a voice note or photo: the media id gives a short-lived URL, which needs the same token.
    Raises on any failure (the caller tells the sender to try again)."""
    headers = {"Authorization": f"Bearer {os.environ['WHATSAPP_TOKEN']}"}
    meta = httpx.get(MEDIA_URL.format(media_id=media_id), headers=headers, timeout=TIMEOUT_S)
    meta.raise_for_status()
    info = meta.json()
    if int(info.get("file_size") or 0) > MAX_MEDIA_BYTES:
        raise ValueError("media too large")
    r = httpx.get(info["url"], headers=headers, timeout=30.0)
    r.raise_for_status()
    trace.write("media", "download", mime=info.get("mime_type"), bytes=len(r.content))
    return r.content, info.get("mime_type", "")
