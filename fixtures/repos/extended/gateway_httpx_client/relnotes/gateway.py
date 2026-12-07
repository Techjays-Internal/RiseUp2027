"""Client for the internal text-generation gateway (not a public SDK)."""

import os

import httpx


class GatewayClient:
    def __init__(self, base_url: str | None = None, http: httpx.Client | None = None) -> None:
        base = base_url or os.environ.get("RELNOTES_GATEWAY_URL", "http://textgen.internal:8080")
        self._http = http or httpx.Client(base_url=base, timeout=60)

    def generate(self, prompt: str, temperature: float = 0.3, max_new_tokens: int = 600) -> str:
        resp = self._http.post(
            "/v2/generate",
            json={"inputs": prompt, "parameters": {"temperature": temperature, "max_new_tokens": max_new_tokens}},
        )
        resp.raise_for_status()
        return resp.json()["generated_text"]
