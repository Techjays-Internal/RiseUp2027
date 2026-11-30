"""Minimal OpenAI-compatible chat client (standard library only), plus .env loading."""
from __future__ import annotations

import http.client
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path


def load_env(path: str | Path = ".env") -> None:
    p = Path(path)
    if not p.is_file():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


class LLMError(Exception):
    pass


RETRY_STATUS = {429, 500, 502, 503, 504}   # rate limit and transient gateway errors


def _retry_wait(attempt: int, e: urllib.error.HTTPError | None = None) -> float:
    """Seconds to wait before the next attempt: Retry-After if the gateway sent one, else 2, 4, 8 ... capped at 30."""
    try:
        ra = float(e.headers.get("Retry-After")) if e is not None and e.headers else None
    except (TypeError, ValueError):
        ra = None
    return min(ra if ra is not None else 2.0 * 2 ** attempt, 30.0)


def chat(messages: list[dict], timeout: int = 180, retries: int | None = None) -> dict:
    """One chat completion. Returns {"text", "prompt_tokens", "completion_tokens", "latency_ms", "model", "attempts"}.

    No temperature, max_tokens or seed are sent: the SubAPI gateway rejects them.
    429 and 5xx answers and dropped connections are retried with backoff (OPSLENS_RETRIES, default 2).
    A refused connection (gateway not running) and a client timeout are not retried.
    latency_ms covers every attempt, including the waits.
    """
    base = os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1").rstrip("/")
    model = os.environ.get("OPSLENS_MODEL", "claude/sonnet")
    retries = int(os.environ.get("OPSLENS_RETRIES", "2")) if retries is None else retries
    body = {"model": model, "messages": messages, "response_format": {"type": "json_object"}}
    req = urllib.request.Request(f"{base}/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": f"Bearer {os.environ.get('OPENAI_API_KEY', 'local-dev')}"})
    start = time.monotonic()
    for attempt in range(retries + 1):
        last = attempt == retries
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
            break
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            if e.code not in RETRY_STATUS or last:
                raise LLMError(f"Model endpoint returned {e.code} after {attempt + 1} attempt(s): {detail}") from e
            wait = _retry_wait(attempt, e)
        except TimeoutError as e:
            raise LLMError(f"Model endpoint at {base} did not answer within {timeout}s.") from e
        except urllib.error.URLError as e:
            if isinstance(e.reason, ConnectionRefusedError) or last:
                raise LLMError(f"Could not reach the model endpoint at {base}: {e.reason}. Is the gateway running?") from e
            wait = _retry_wait(attempt)
        except (OSError, http.client.HTTPException) as e:   # connection reset or closed mid-answer
            if last:
                raise LLMError(f"Connection to the model endpoint at {base} failed: {type(e).__name__}: {e}") from e
            wait = _retry_wait(attempt)
        time.sleep(wait)
    try:
        data = json.loads(raw)
        text = data["choices"][0]["message"]["content"] or ""
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise LLMError(f"Unexpected response from the model endpoint: {raw[:300]!r}") from e
    usage = data.get("usage") or {}
    return {"text": text, "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
            "latency_ms": round((time.monotonic() - start) * 1000), "model": data.get("model", model), "attempts": attempt + 1}
