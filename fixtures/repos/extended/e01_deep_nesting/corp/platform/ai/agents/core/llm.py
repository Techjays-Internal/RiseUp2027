"""Thin chat-completions client; the only place the model is called."""

import os

from openai import OpenAI

MODEL = os.environ.get("AGENT_MODEL", "gpt-4o-mini")


class LLMClient:
    def __init__(self, client: OpenAI | None = None) -> None:
        self.client = client or OpenAI()

    def complete(self, messages: list[dict], tools: list[dict] | None = None):
        resp = self.client.chat.completions.create(model=MODEL, messages=messages, tools=tools)
        return resp.choices[0].message
