"""Model access through SubAPI (or any OpenAI-compatible endpoint), configured from .env."""
from __future__ import annotations

import json
import os
import random
import time
import urllib.request
from urllib.parse import urlparse

import openai
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1")
API_KEY = os.getenv("OPENAI_API_KEY", "local-dev")
DEFAULT_MODEL = os.getenv("OPENAI_MODEL", "claude")


def make_client() -> openai.OpenAI:
    # max_retries=0: SubAPI asks clients not to retry blindly; we retry below on purpose.
    return openai.OpenAI(base_url=BASE_URL, api_key=API_KEY, max_retries=0,
                         timeout=float(os.getenv("TRIAGE_TIMEOUT_S", "200")))


def check_gateway() -> None:
    """Fail fast with a clear message if the local SubAPI gateway is not running."""
    url = urlparse(BASE_URL)
    if url.hostname not in ("127.0.0.1", "localhost"):
        return
    health = f"{url.scheme}://{url.netloc}/health"
    try:
        req = urllib.request.Request(health, headers={"Authorization": f"Bearer {API_KEY}"})
        with urllib.request.urlopen(req, timeout=5) as r:
            body = json.loads(r.read())
    except Exception as e:  # noqa: BLE001 - any failure means the same thing to the user
        raise SystemExit(f"SubAPI is not reachable at {health} ({e}).\n"
                         "Start it first: cd subapi && npm start   (see README, Setup)") from None
    paused = body.get("paused_providers") or {}
    if paused:
        print(f"Warning: SubAPI has paused providers (usage limit): {paused}")


# Retry policy (Week 2). SubAPI's emulated tool calling sometimes returns 502
# invalid_provider_output; queued requests can time out; a usage limit gives 429 + Retry-After.
MAX_ATTEMPTS = int(os.getenv("TRIAGE_MAX_ATTEMPTS", "4"))
BACKOFF_BASE_S = float(os.getenv("TRIAGE_BACKOFF_BASE_S", "2"))
BACKOFF_CAP_S = 30.0
MAX_RETRY_AFTER_S = 120.0
RETRY_STATUS = {500, 502, 503, 504}
_sleep = time.sleep  # tests replace this


def backoff(attempt: int) -> float:
    """Exponential backoff with full jitter: up to 2s, 4s, 8s... capped at 30s."""
    return round(random.uniform(0.5, 1.0) * min(BACKOFF_CAP_S, BACKOFF_BASE_S * 2 ** (attempt - 1)), 2)


def chat(client: openai.OpenAI, on_retry=None, max_attempts: int | None = None, **kwargs):
    """One chat completion with retries. Returns (response, latency_ms, attempts).

    Retries 429 (waiting out Retry-After, up to 2 minutes), 5xx such as SubAPI's 502 for
    malformed tool-call output, timeouts and connection errors, with exponential backoff and
    jitter. Other errors (400, 401...) are raised at once: retrying won't fix them.
    on_retry(attempt, error, wait_s) is called before each wait so the caller can trace it.
    """
    max_attempts = max_attempts or MAX_ATTEMPTS
    attempts = 0
    while True:
        attempts += 1
        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(**kwargs)
            return resp, round((time.perf_counter() - t0) * 1000), attempts
        except openai.RateLimitError as e:
            wait = float(e.response.headers.get("retry-after") or backoff(attempts))
            if attempts >= max_attempts or wait > MAX_RETRY_AFTER_S:
                raise
            error = f"429 rate limited: {e}"
        except openai.APIStatusError as e:
            if e.status_code not in RETRY_STATUS or attempts >= max_attempts:
                raise
            wait, error = backoff(attempts), f"{e.status_code}: {e}"
        except (openai.APITimeoutError, openai.APIConnectionError) as e:
            if attempts >= max_attempts:
                raise
            wait, error = backoff(attempts), f"{type(e).__name__}: {e}"
        if on_retry:
            on_retry(attempts, error[:300], wait)
        _sleep(wait)
