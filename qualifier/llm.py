"""Where model calls go (DECISIONS.md D19).

LLM_BACKEND=subapi (default): a local subAPI gateway (https://github.com/arjun-techjays/subAPI), an
OpenAI-compatible Chat Completions endpoint that runs each request through the signed-in Claude Code CLI.
No API key is used. LLM_BACKEND=anthropic: the Anthropic API with ANTHROPIC_API_KEY (production path).

The raw loop and the pipeline were written against the Anthropic Messages API. `SubAPIClient` offers the
same `client.messages.create(...)` call and response shape, so those builds do not change with the backend.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import httpx

from . import config


class _Block(SimpleNamespace):
    def model_dump(self, exclude_none: bool = False) -> dict:
        return {k: v for k, v in vars(self).items() if not (exclude_none and v is None)}


def _to_openai(system: str, messages: list[dict]) -> list[dict]:
    """Anthropic-style messages -> Chat Completions messages."""
    out: list[dict] = [{"role": "system", "content": system}] if system else []
    for m in messages:
        content = m["content"]
        if isinstance(content, str):
            out.append({"role": m["role"], "content": content})
        elif m["role"] == "assistant":
            text = " ".join(b["text"] for b in content if b["type"] == "text")
            calls = [{"id": b["id"], "type": "function",
                      "function": {"name": b["name"], "arguments": json.dumps(b["input"])}}
                     for b in content if b["type"] == "tool_use"]
            out.append({"role": "assistant", "content": text or None, **({"tool_calls": calls} if calls else {})})
        else:  # a user turn made of tool results
            for b in content:
                if b["type"] == "tool_result":
                    out.append({"role": "tool", "tool_call_id": b["tool_use_id"], "content": str(b["content"])})
                else:
                    out.append({"role": "user", "content": b.get("text", "")})
    return out


class SubAPIClient:
    """The part of `anthropic.Anthropic()` this repo uses, served by subAPI."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None, timeout: float | None = None):
        self.messages = self
        self._http = httpx.Client(base_url=base_url or config.SUBAPI_BASE_URL, timeout=timeout or config.SUBAPI_TIMEOUT_S,
                                  headers={"Authorization": f"Bearer {api_key or config.SUBAPI_API_KEY}"})

    def create(self, *, model: str, messages: list[dict], system: str = "", tools: list[dict] | None = None,
               max_tokens: int | None = None, **_: Any) -> Any:
        # max_tokens is not sent: the CLI behind subAPI cannot honour it and the gateway rejects it.
        body: dict = {"model": model, "messages": _to_openai(system, messages)}
        if tools:
            body["tools"] = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
                                                               "parameters": t["input_schema"]}} for t in tools]
        for _ in range(1 + config.SUBAPI_RETRIES):  # 502 = the CLI's answer was not a usable tool call; it is intermittent
            r = self._http.post("/chat/completions", json=body)
            if r.status_code != 502:
                break
        data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code != 200:
            err = data.get("error") or {}
            raise RuntimeError(f"subAPI {r.status_code} {err.get('code', '')}: {err.get('message', r.text[:300])}")
        msg, usage = data["choices"][0]["message"], data.get("usage") or {}
        blocks = [_Block(type="text", text=msg["content"])] if msg.get("content") else []
        for c in msg.get("tool_calls") or []:
            blocks.append(_Block(type="tool_use", id=c["id"], name=c["function"]["name"],
                                 input=json.loads(c["function"]["arguments"] or "{}")))
        return SimpleNamespace(content=blocks, stop_reason="tool_use" if msg.get("tool_calls") else "end_turn",
                               usage=SimpleNamespace(input_tokens=int(usage.get("prompt_tokens", 0)),
                                                     output_tokens=int(usage.get("completion_tokens", 0))))


def client() -> Any:
    """Client for the raw loop and the pipeline."""
    if config.LLM_BACKEND == "anthropic":
        import anthropic
        return anthropic.Anthropic()  # reads ANTHROPIC_API_KEY from env (.env loaded in config)
    return SubAPIClient()


def chat_model(model: str) -> Any:
    """Model for the Deep Agents build: a LangChain chat model, or an `anthropic:<id>` string."""
    if config.LLM_BACKEND == "anthropic":
        return model if ":" in model else f"anthropic:{model}"
    from langchain_openai import ChatOpenAI
    return ChatOpenAI(model=model.split(":")[-1], base_url=config.SUBAPI_BASE_URL, api_key=config.SUBAPI_API_KEY,
                      max_retries=config.SUBAPI_RETRIES, timeout=config.SUBAPI_TIMEOUT_S)
