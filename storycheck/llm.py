"""Minimal OpenAI-compatible Chat Completions client (standard library only).

Reads OPENAI_BASE_URL, OPENAI_API_KEY and OPENAI_MODEL from the environment
(.env is loaded by storycheck.env). No temperature or max_tokens is sent,
because the gateway used here rejects them. Retries are bounded and limited to
one failure type (see chat): a blind retry loop only burns subscription
allowance on a paused provider.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request

TIMEOUT_S = 150


class LLMError(Exception):
    pass


RETRYABLE = ("invalid_provider_output", "empty_provider_output")
MAX_ATTEMPTS = 3


def chat(messages: list, tools: list | None = None, tool_choice=None, model: str | None = None) -> dict:
    """One chat completion. Retries only when the gateway reports that the CLI produced an
    unusable reply (HTTP 502 with a known code), at most MAX_ATTEMPTS in total, with a short
    pause. A usage-limit 429 is never retried: the provider is paused and a retry cannot help.
    """
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return _chat_once(messages, tools, tool_choice, model)
        except LLMError as e:
            if attempt == MAX_ATTEMPTS or not any(code in str(e) for code in RETRYABLE):
                raise
            time.sleep(2 * attempt)
    raise LLMError("unreachable")


def _chat_once(messages: list, tools: list | None, tool_choice, model: str | None) -> dict:
    base = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/")
    body = {"model": model or os.environ.get("OPENAI_MODEL", "claude"), "messages": messages}
    if tools:
        body["tools"] = tools
        body["parallel_tool_calls"] = False
        if tool_choice:
            body["tool_choice"] = tool_choice
    req = urllib.request.Request(
        base + "/chat/completions", data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ.get("OPENAI_API_KEY", "local-dev")})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise LLMError(f"HTTP {e.code} from model endpoint: {detail}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise LLMError(f"model endpoint unreachable at {base}: {e}") from e
    latency_ms = int((time.time() - t0) * 1000)

    try:
        msg = data["choices"][0]["message"]
    except (KeyError, IndexError, TypeError) as e:
        raise LLMError(f"unexpected response shape: {str(data)[:300]}") from e
    calls = []
    for tc in msg.get("tool_calls") or []:
        try:
            args = json.loads(tc["function"].get("arguments") or "{}")
        except json.JSONDecodeError:
            args = {}
        if not isinstance(args, dict):
            args = {}
        calls.append({"id": tc["id"], "name": tc["function"]["name"], "args": args})
    u = data.get("usage") or {}
    usage = {"prompt_tokens": int(u.get("prompt_tokens") or 0),
             "completion_tokens": int(u.get("completion_tokens") or 0),
             "cached_tokens": int((u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)}
    # Keep only fields the endpoint accepts when the message is sent back.
    clean = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"):
        clean["tool_calls"] = msg["tool_calls"]
    return {"message": clean, "content": msg.get("content"), "tool_calls": calls,
            "usage": usage, "latency_ms": latency_ms}
