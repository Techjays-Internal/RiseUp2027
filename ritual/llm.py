"""Optional LLM layer. Standard library only.

Sends a system prompt plus the ritual input as JSON to the Anthropic Messages API and parses
the JSON reply. Only used when you pass --llm; the rules baseline in core.py needs no key.

Privacy: this sends your calendar and meeting notes to the API. Use the synthetic fixtures
in evals/fixtures while you build, and check your company's data policy before real data.
"""
import json
import os
import urllib.request
from pathlib import Path

API_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-haiku-5-5"


def call_json(prompt_path, payload, model=None, timeout=60):
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise RuntimeError("--llm needs ANTHROPIC_API_KEY in the environment")
    model = model or os.environ.get("RITUAL_MODEL", DEFAULT_MODEL)
    system = Path(prompt_path).read_text(encoding="utf-8")
    body = json.dumps({
        "model": model,
        "max_tokens": 2000,
        "system": system,
        "messages": [{"role": "user", "content": json.dumps(payload)}],
    }).encode("utf-8")
    req = urllib.request.Request(API_URL, data=body, headers={
        "content-type": "application/json",
        "x-api-key": key,
        "anthropic-version": "2023-06-01",
    })
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        reply = json.load(resp)
    text = "".join(block.get("text", "") for block in reply.get("content", [])
                   if block.get("type") == "text")
    # Tolerate a fenced or prefixed reply: take the outermost JSON object.
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("model reply contained no JSON object")
    usage = reply.get("usage", {})
    meta = {
        "model": reply.get("model", model),
        "input_tokens": usage.get("input_tokens"),
        "output_tokens": usage.get("output_tokens"),
    }
    return json.loads(text[start:end + 1]), meta
