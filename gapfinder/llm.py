"""Minimal model client using only the standard library.

Two backends, chosen by environment variables:

1. Anthropic Messages API (default when ANTHROPIC_API_KEY is set).
   Needs ANTHROPIC_API_KEY, and optionally GAPFINDER_MODEL.

2. Any OpenAI-compatible Chat Completions endpoint (when GAPFINDER_BASE_URL is set).
   Covers the local subAPI gateway and Google Gemini's OpenAI-compatible endpoint.
   Needs GAPFINDER_BASE_URL, optionally GAPFINDER_API_KEY (subAPI accepts "local-dev"
   or nothing), and GAPFINDER_MODEL (for subAPI, "claude" or "claude/sonnet").

No SDK dependency, so it can be rolled out inside locked-down corporate Python environments.
"""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
DEFAULT_ANTHROPIC_MODEL = "claude-sonnet-5-5"
DEFAULT_COMPAT_MODEL = "claude"  # subAPI's default routing name


class LLMError(RuntimeError):
    pass


def base_url() -> str | None:
    value = os.environ.get("GAPFINDER_BASE_URL", "").strip().rstrip("/")
    return value or None


def available() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY") or base_url())


def model_name() -> str:
    if os.environ.get("GAPFINDER_MODEL"):
        return os.environ["GAPFINDER_MODEL"]
    return DEFAULT_COMPAT_MODEL if base_url() else DEFAULT_ANTHROPIC_MODEL


def backend_name() -> str:
    if base_url():
        return "openai-compatible"
    return "anthropic"


def ask_json(system: str, user: str, max_tokens: int = 4000, timeout: int = 120):
    """Send one request and return the parsed JSON from the reply."""
    if base_url():
        text = _ask_openai_compatible(system, user, max_tokens, timeout=max(timeout, 300))
    else:
        text = _ask_anthropic(system, user, max_tokens, timeout)
    return parse_json_loose(text)


def _post(url: str, body: dict, headers: dict, timeout: int, label: str) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode("utf-8"),
        headers={"content-type": "application/json", **headers}, method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:  # surface the server's own error message
        detail = exc.read().decode("utf-8", errors="replace")
        raise LLMError(f"{label} returned {exc.code}: {detail[:300]}") from exc


def _ask_anthropic(system: str, user: str, max_tokens: int, timeout: int) -> str:
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise LLMError("ANTHROPIC_API_KEY is not set")
    payload = _post(
        ANTHROPIC_URL,
        {"model": model_name(), "max_tokens": max_tokens, "system": system,
         "messages": [{"role": "user", "content": user}]},
        {"x-api-key": api_key, "anthropic-version": API_VERSION},
        timeout, "Claude API",
    )
    return "".join(block.get("text", "") for block in payload.get("content", [])
                   if block.get("type") == "text")


def _ask_openai_compatible(system: str, user: str, max_tokens: int, timeout: int) -> str:
    key = os.environ.get("GAPFINDER_API_KEY", "local-dev")
    body = {"model": model_name(), "stream": False,
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]}
    # subAPI rejects max_tokens (it cannot honour token limits), so it is left out here.
    # Thinking effort is optional: low, medium, high, xhigh or max. Unset = the gateway default.
    effort = os.environ.get("GAPFINDER_REASONING_EFFORT")
    if effort:
        body["reasoning_effort"] = effort
    payload = _post(
        f"{base_url()}/chat/completions",
        body,
        {"authorization": f"Bearer {key}"},
        timeout, "Model gateway",
    )
    try:
        return payload["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise LLMError(f"Unexpected reply shape from the model gateway: {str(payload)[:200]}") from exc


def parse_json_loose(text: str):
    """Parse JSON even if the model wrapped it in a code fence or prose."""
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    candidate = fenced.group(1) if fenced else text
    start = min([i for i in (candidate.find("["), candidate.find("{")) if i != -1], default=-1)
    if start == -1:
        raise LLMError("No JSON found in model reply")
    return json.JSONDecoder().raw_decode(candidate[start:])[0]
