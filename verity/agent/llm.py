"""Model clients. Any OpenAI-compatible Chat Completions endpoint works (subAPI locally, a real API in prod)."""
import json
import os
import time
from dataclasses import dataclass
from typing import Protocol


@dataclass
class ModelReply:
    message: dict  # OpenAI-style assistant message: role, content, tool_calls
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: int = 0
    model: str = ""
    cached_tokens: int = 0  # prompt tokens served from the provider's prompt cache, if it reports them


class ChatModel(Protocol):
    def complete(self, messages: list[dict], tools: list[dict]) -> ModelReply: ...


def tool_call(name: str, **args) -> dict:
    return {"name": name, "arguments": json.dumps(args)}


class ScriptedModel:
    """Replays a fixed list of turns; each turn is a list of tool calls. For deterministic tests and grader checks."""

    def __init__(self, turns: list[list[dict]]):
        self.turns, self.i = turns, 0

    def complete(self, messages, tools):
        calls = self.turns[self.i] if self.i < len(self.turns) else []
        self.i += 1
        msg = {"role": "assistant", "content": None if calls else "(no tool call)"}
        if calls:
            msg["tool_calls"] = [{"id": f"call_{self.i}_{n}", "type": "function", "function": c}
                                 for n, c in enumerate(calls)]
        return ModelReply(msg, model="scripted")


class OpenAICompatModel:
    def __init__(self, model: str | None = None):
        from openai import OpenAI

        self.model = model or os.getenv("VERITY_MODEL", "claude")
        self.client = OpenAI(base_url=os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                             api_key=os.getenv("OPENAI_API_KEY", "local-dev"), max_retries=0, timeout=180)
        # Prompt caching: providers that support it (e.g. OpenAI's prompt_cache_key) route runs sharing our
        # static prefix to the same cache. Off by default because some gateways reject unknown parameters.
        key = os.getenv("VERITY_PROMPT_CACHE_KEY")
        self.extra = {"extra_body": {"prompt_cache_key": key}} if key else {}

    def complete(self, messages, tools):
        from openai import InternalServerError

        start = time.perf_counter()
        for attempt in range(2):  # one retry: the gateway sometimes gets a malformed tool-call envelope
            try:
                resp = self.client.chat.completions.create(model=self.model, messages=messages, tools=tools,
                                                           tool_choice="auto", **self.extra)
                break
            except InternalServerError:
                if attempt:
                    raise
        latency = int((time.perf_counter() - start) * 1000)
        m = resp.choices[0].message
        msg = {"role": "assistant", "content": m.content or ("" if not m.tool_calls else None)}
        if m.tool_calls:  # gateways reject tool_calls: null, so omit the field when empty
            msg["tool_calls"] = [{"id": c.id, "type": "function",
                                  "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                 for c in m.tool_calls]
        u = resp.usage
        details = getattr(u, "prompt_tokens_details", None)
        return ModelReply(msg, getattr(u, "prompt_tokens", 0) or 0, getattr(u, "completion_tokens", 0) or 0,
                          latency, resp.model or self.model, getattr(details, "cached_tokens", 0) or 0)
