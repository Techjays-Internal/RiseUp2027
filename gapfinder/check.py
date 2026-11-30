"""Confirm the API key and model work before running a deal.

    python3 -m gapfinder.check

Sends one tiny request. It costs fractions of a cent and contains no client data.
"""
from __future__ import annotations

import sys

from . import llm

HINTS = {
    "401": "The key was rejected. Check for typos, extra spaces, or a revoked key.",
    "403": "The key is not allowed to do this. Ask the team whether it has API access enabled.",
    "404": "The model name was not found for this key. Ask the team which model to use, then set GAPFINDER_MODEL.",
    "429": "Rate or spend limit reached. Wait a minute and retry, or ask the team to raise the limit.",
    "400": "The request was refused. Often a billing or credit problem; ask the team to check the account balance.",
    "529": "The API is overloaded right now. Retry in a few minutes.",
    "provider_rate_limit": "The gateway's subscription window is used up. Check GET /health for paused_until, then retry.",
}


def main() -> int:
    if not llm.available():
        print("No model is configured in this terminal.")
        print("Set ANTHROPIC_API_KEY, or GAPFINDER_BASE_URL for a local gateway (see docs/GETTING_STARTED_API.md).")
        return 1

    print(f"Backend: {llm.backend_name()}")
    print(f"Model: {llm.model_name()}")
    try:
        reply = llm.ask_json(
            system="You are a connection test. Reply with only the JSON array [\"ok\"].",
            user="ping",
            max_tokens=20,
            timeout=30,
        )
    except llm.LLMError as exc:
        message = str(exc)
        print(f"FAILED: {message}")
        for code, hint in HINTS.items():
            if f"returned {code}" in message:
                print(f"What to do: {hint}")
                break
        return 1
    except Exception as exc:  # network problems, DNS, proxy, and so on
        print(f"FAILED: could not reach the API ({exc.__class__.__name__}: {exc})")
        print("What to do: check the internet connection and any VPN or proxy your company requires.")
        return 1

    if reply == ["ok"]:
        print("OK: the key works and the model responded.")
        return 0
    print(f"Connected, but the reply was unexpected: {reply!r}. The model may not be following instructions well.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
