"""Post a message to the team chat webhook."""

import os

import httpx

WEBHOOK_URL = os.environ.get("NOTIFIER_WEBHOOK_URL", "https://chat.example.com/hooks/oncall")


async def publish_reply(text: str) -> int:
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.post(WEBHOOK_URL, json={"text": text})
        return resp.status_code
