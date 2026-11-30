"""Thin OpenAI-SDK client for the OpenAI-compatible endpoint in .env.

Every call is traced (tokens, latency). Tests swap the client with `set_client()`.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from .config import get_settings
from .tracing import Tracer, preview


@dataclass
class ChatResult:
    content: str
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: int = 0

    def as_message(self) -> dict[str, Any]:
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = self.tool_calls
        return msg


_client: Any = None
_NO_TEMPERATURE: set[str] = set()  # models that reject temperature=0


def set_client(client: Any) -> None:
    """Replace the OpenAI client (used by tests with a scripted fake)."""
    global _client
    _client = client


def get_client() -> Any:
    global _client
    if _client is None:
        from openai import OpenAI

        s = get_settings()
        if not s.configured:
            raise RuntimeError("Model not configured: set OPENAI_API_KEY and MODEL_NAME in .env")
        # An empty OPENAI_BASE_URL in .env must mean "default", not "" (the SDK would read the env var).
        _client = OpenAI(api_key=s.api_key, base_url=s.base_url or "https://api.openai.com/v1", timeout=120)
    return _client


def _estimate_tokens(obj: Any) -> int:
    return max(1, len(json.dumps(obj, default=str)) // 4)


def chat(messages: list[dict[str, Any]], *, tracer: Tracer, node: str,
         tools: list[dict[str, Any]] | None = None) -> ChatResult:
    settings = get_settings()
    kwargs: dict[str, Any] = {"model": settings.model or "fake", "messages": messages}
    if settings.model not in _NO_TEMPERATURE:
        kwargs["temperature"] = 0
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"
    t0 = time.time()
    try:
        try:
            resp = get_client().chat.completions.create(**kwargs)
        except Exception as exc:
            # Some reasoning models only accept the default temperature: retry once without it.
            if "temperature" in kwargs and "temperature" in str(exc).lower():
                _NO_TEMPERATURE.add(settings.model)
                kwargs.pop("temperature")
                resp = get_client().chat.completions.create(**kwargs)
            else:
                raise
    except Exception as exc:  # surface in the trace, then re-raise
        tracer.log("model_call", node=node, error=f"{type(exc).__name__}: {exc}",
                   latency_ms=int((time.time() - t0) * 1000))
        raise
    latency = int((time.time() - t0) * 1000)
    msg = resp.choices[0].message
    tool_calls = [
        {"id": tc.id, "type": "function",
         "function": {"name": tc.function.name, "arguments": tc.function.arguments or "{}"}}
        for tc in (getattr(msg, "tool_calls", None) or [])
    ]
    usage = getattr(resp, "usage", None)
    estimated = usage is None
    tokens_in = getattr(usage, "prompt_tokens", None) or _estimate_tokens(messages)
    tokens_out = getattr(usage, "completion_tokens", None) or _estimate_tokens([msg.content, tool_calls])
    result = ChatResult(content=msg.content or "", tool_calls=tool_calls,
                        tokens_in=tokens_in, tokens_out=tokens_out, latency_ms=latency)
    tracer.log(
        "model_call", node=node, model=settings.model,
        tool_calls_requested=[tc["function"]["name"] for tc in tool_calls],
        output_preview=preview(msg.content or ""),
        tokens_in=tokens_in, tokens_out=tokens_out, tokens_estimated=estimated, latency_ms=latency,
    )
    return result


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str) -> Any:
    """Parse the first JSON object in a model reply (tolerates code fences and prose)."""
    text = text.strip()
    m = _FENCE.search(text)
    if m:
        text = m.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
