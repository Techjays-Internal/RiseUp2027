"""One Chat Completions call over plain HTTP. No SDK, no retries.

SubAPI rejects temperature, max_tokens and similar tuning fields, so none are
sent. Retries are deliberately off: a retry loop only burns subscription
allowance (see the SubAPI README).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class LLMError(Exception):
    pass


def chat(settings, messages: list[dict], tools: list[dict]) -> tuple[dict, dict, int]:
    """Return (assistant_message, usage, latency_ms)."""
    body = {"model": settings.model, "messages": messages}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    request = urllib.request.Request(
        settings.base_url + "/chat/completions",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.api_key}"},
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=settings.timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            error = json.loads(exc.read().decode("utf-8")).get("error", {})
            detail = f"{error.get('code', '')}: {error.get('message', '')}".strip(": ")
        except Exception:
            pass
        raise LLMError(f"HTTP {exc.code} from the model endpoint. {detail}".strip()) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise LLMError(f"Could not reach the model endpoint at {settings.base_url} "
                       f"({exc.__class__.__name__}). Is the gateway running?") from None
    except ValueError:
        raise LLMError("The model endpoint returned something that is not JSON.") from None
    latency_ms = int((time.perf_counter() - started) * 1000)
    try:
        message = payload["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        raise LLMError("The model endpoint returned no message.") from None
    return message, payload.get("usage") or {}, latency_ms
