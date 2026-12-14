"""Thin wrapper around the Anthropic Messages API."""

import os

from anthropic import Anthropic


class LLMClient:
    def __init__(self, client: Anthropic | None = None, model: str | None = None) -> None:
        self._client = client or Anthropic()
        self.model = model or os.environ.get("ASSISTANT_MODEL", "claude-haiku")

    def chat(self, messages: list[dict], system: str = "", max_tokens: int = 512) -> str:
        resp = self._client.messages.create(
            model=self.model, max_tokens=max_tokens, system=system, messages=messages
        )
        return "".join(b.text for b in resp.content if getattr(b, "type", "text") == "text")
