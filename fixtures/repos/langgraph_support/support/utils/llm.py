"""Thin client for the in-house summarisation gateway."""

import os

import httpx


class GatewayClient:
    def __init__(self, base_url: str | None = None) -> None:
        self.base_url = base_url or os.environ.get("SUPPORT_GATEWAY_URL", "http://gateway.internal")

    def complete(self, prompt: str, max_tokens: int = 256) -> str:
        resp = httpx.post(
            f"{self.base_url}/v1/generate",
            json={"prompt": prompt, "max_tokens": max_tokens},
            timeout=30,
        )
        resp.raise_for_status()
        return resp.json()["text"]
