"""Lowest layer: the only code that calls the Anthropic SDK."""

import os

import anthropic

MODEL = os.environ.get("LAYERED_MODEL", "claude-sonnet-4-5")


class ClaudeTransport:
    def __init__(self, client=None) -> None:
        self.client = client or anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY"))

    def send(self, system: str, messages: list[dict]) -> str:
        resp = self.client.messages.create(
            model=MODEL,
            max_tokens=512,
            system=system,
            messages=messages,
        )
        return resp.content[0].text
