"""Minimal Ollama chat client over raw HTTP."""

import os

import requests

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434/api/chat")
MODEL = os.environ.get("OLLAMA_MODEL", "llama3.1")


class OllamaClient:
    def __init__(self, url: str = URL, model: str = MODEL) -> None:
        self.url = url
        self.model = model

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> dict:
        payload = {"model": self.model, "messages": messages, "tools": tools or [], "stream": False}
        resp = requests.post(self.url, json=payload, timeout=60)
        resp.raise_for_status()
        return resp.json()["message"]
