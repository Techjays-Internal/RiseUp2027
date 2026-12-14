"""Test helpers for M02 and later modules (request builders, non-canary secrets).

Not imported by the proxy at runtime.
"""

from __future__ import annotations

import random
import string
from typing import Any

from telltale_proxy.formats import SSEParser

MOCK_BASE = "http://mock-provider"
MOCK_KEYS = {"anthropic": "mock-anthropic-key", "openai": "mock-openai-key"}


def anthropic_body(
    text: str, *, stream: bool = False, history: list | None = None, model: str = "claude-sonnet"
) -> dict[str, Any]:
    messages = list(history or []) + [{"role": "user", "content": text}]
    return {"model": model, "max_tokens": 64, "messages": messages, "stream": stream}


def openai_body(
    text: str, *, stream: bool = False, history: list | None = None, model: str = "gpt-default"
) -> dict[str, Any]:
    messages = list(history or []) + [{"role": "user", "content": text}]
    return {"model": model, "messages": messages, "stream": stream}


def fake_aws_key() -> str:
    """A real-format AWS key that is NOT a canary (built at runtime; never committed)."""
    rng = random.Random()
    tail = "".join(rng.choice(string.ascii_uppercase + string.digits) for _ in range(16))
    return "AK" + "IA" + tail


def sse_events(text: str) -> list[dict[str, Any]]:
    parser = SSEParser()
    return parser.feed(text) + parser.flush()
