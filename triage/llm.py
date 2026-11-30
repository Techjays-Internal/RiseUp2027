"""Model access through SubAPI (or any OpenAI-compatible endpoint), configured from .env."""
from __future__ import annotations

import json
import os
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


def chat(client: openai.OpenAI, **kwargs):
    """One chat completion. Returns (response, latency_ms, attempts).

    Week 1 keeps retries minimal: wait out a 429 (honouring Retry-After, up to 60s) and
    retry once on unusable model output, which SubAPI's emulated tool calling sometimes
    produces. Week 2: make this a proper retry/backoff policy and record it in the trace.
    """
    attempts = 0
    while True:
        attempts += 1
        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(**kwargs)
            return resp, round((time.perf_counter() - t0) * 1000), attempts
        except openai.RateLimitError as e:
            wait = float(e.response.headers.get("retry-after", "10"))
            if attempts >= 3 or wait > 60:
                raise
            time.sleep(wait)
        except openai.APIStatusError as e:
            if e.status_code == 502 and attempts < 2:
                continue
            raise
