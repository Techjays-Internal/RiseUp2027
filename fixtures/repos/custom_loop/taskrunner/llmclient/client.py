"""Client for the company inference service (not a public SDK)."""

import json
import os
import urllib.request


class InferenceClient:
    def __init__(self, endpoint: str | None = None, token: str | None = None) -> None:
        self.endpoint = endpoint or os.environ["INFERENCE_URL"]
        self.token = token or os.environ.get("INFERENCE_TOKEN", "")

    def generate(self, prompt: str, temperature: float = 0.2) -> str:
        body = json.dumps({"prompt": prompt, "temperature": temperature}).encode()
        req = urllib.request.Request(
            self.endpoint,
            data=body,
            headers={"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read())["completion"]
