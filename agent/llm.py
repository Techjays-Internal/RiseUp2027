"""
llm.py: the ONE place that talks to Claude.

HOW THE CALL TRAVELS
    this file --> subAPI (running in WSL at 127.0.0.1:8787)
              --> the Claude command-line tool, using your Claude Team login
              --> Claude --> back the same way

    subAPI speaks the widely used "OpenAI-compatible" format, so we use the
    standard `openai` Python library and just point it at subAPI's address.
    Moving to a real paid API later means changing .env, not code.

WHAT ask() RETURNS
    Claude's reply message. It either has:
      - .content     -> a final text answer, or
      - .tool_calls  -> "please run tool X with these arguments"
    plus usage (tokens) and how long the call took, which the trace will record.

SELF-TEST (subAPI must be running)
    python agent/llm.py
"""

from __future__ import annotations

import os
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")                      # reads LLM_BASE_URL, LLM_API_KEY, LLM_MODEL

MODEL = os.getenv("LLM_MODEL", "claude")

_client = OpenAI(
    base_url=os.getenv("LLM_BASE_URL", "http://127.0.0.1:8787/v1"),
    api_key=os.getenv("LLM_API_KEY", "local-dev"),
    max_retries=0,   # subAPI advice: don't hammer it with retries (we add smart retries in Week 2)
    timeout=150,     # seconds; subAPI may queue a request for a while
)


def ask(messages: list[dict], tools: list[dict] | None = None, model: str | None = None) -> dict:
    """Send the conversation (and optional tools) to Claude; return reply + usage + latency."""
    start = time.perf_counter()
    kwargs = {"model": model or MODEL, "messages": messages}
    if tools:
        kwargs["tools"] = tools
        kwargs["tool_choice"] = "auto"      # Claude decides: call a tool or answer
    response = _client.chat.completions.create(**kwargs)
    return {
        "message": response.choices[0].message,
        "finish_reason": response.choices[0].finish_reason,   # "stop" or "tool_calls"
        "usage": response.usage.model_dump() if response.usage else {},
        "latency_s": round(time.perf_counter() - start, 2),
    }


def to_openai_tools(schemas: list[dict]) -> list[dict]:
    """Convert our tool descriptions (tools.TOOL_SCHEMAS) into the OpenAI 'function' format."""
    return [{"type": "function",
             "function": {"name": s["name"], "description": s["description"],
                          "parameters": s["input_schema"]}} for s in schemas]


if __name__ == "__main__":
    print(f"Model: {MODEL}  via  {_client.base_url}")
    r = ask([{"role": "user", "content": "Reply with exactly: InsightPilot is connected."}])
    print("Answer :", r["message"].content)
    print("Tokens :", r["usage"].get("total_tokens"), "| Time:", r["latency_s"], "s")
