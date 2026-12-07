"""Local fallback model served by Ollama."""

import requests

OLLAMA_URL = "http://localhost:11434/api/generate"


def local_generate(prompt: str) -> str:
    resp = requests.post(OLLAMA_URL, json={"model": "llama3", "prompt": prompt, "stream": False}, timeout=60)
    return resp.json()["response"]
