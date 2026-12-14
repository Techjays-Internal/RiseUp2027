"""Email tool: posts a message to a mail API over HTTP."""

import os

import httpx

MAIL_API_URL = os.environ.get("MAIL_API_URL", "https://mail.example.test/v1/send")


async def send_email(to: str, subject: str, body: str) -> dict:
    """Send an email through the mail API."""
    headers = {"Authorization": f"Bearer {os.environ.get('MAIL_API_KEY', '')}"}
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(MAIL_API_URL, json={"to": to, "subject": subject, "body": body}, headers=headers)
        resp.raise_for_status()
        return {"status": resp.status_code, "to": to}
