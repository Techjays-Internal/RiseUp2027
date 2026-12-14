"""Post text to the release channel webhook."""

import os

import requests


def post_to_chat(text: str) -> int:
    url = os.environ.get("RELNOTES_WEBHOOK_URL", "https://chat.example.com/hooks/releases")
    return requests.post(url, json={"text": text}, timeout=10).status_code
