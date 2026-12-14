"""Tests the two model settings the raw loop depends on.

    cd backend
    uv run python ../spikes/raw_loop/check_model.py

1. Context: a prompt of about 6,000 tokens with a code word on its first
   line. A model loaded with 4,096 tokens loses the first line.
2. Thinking: the same short question with and without
   `reasoning_effort: "none"`, with tools attached as in the loop.
"""

import sys
import time
from typing import Any

import httpx
import mail_tools

BASE_URL = "http://localhost:11434/v1"
BASE_MODEL = "gemma4:e4b"
DERIVED_MODEL = "gemma4-e4b-8k"
CODE_WORD = "PELICAN-7421"


def ask(model: str, prompt: str, **extra: Any) -> dict[str, Any]:
    """One chat call. Returns the answer, token counts and latency."""
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "seed": 0,
        "max_tokens": 600,
        **extra,
    }
    started = time.perf_counter()
    reply = httpx.post(
        f"{BASE_URL}/chat/completions", json=payload, timeout=600.0
    )
    reply.raise_for_status()
    data = reply.json()
    message = data["choices"][0]["message"]
    thinking = message.get("reasoning") or message.get("reasoning_content")
    return {
        "answer": (message.get("content") or "").strip()[:60],
        "in": data["usage"]["prompt_tokens"],
        "out": data["usage"]["completion_tokens"],
        "thinking_chars": len(thinking or ""),
        "seconds": round(time.perf_counter() - started, 1),
    }


def main() -> None:
    """Runs both tests and prints the numbers."""
    filler = "\n".join(
        f"Line {i}: nothing of note in this row." for i in range(550)
    )
    long_prompt = (
        f"The code word is {CODE_WORD}.\n{filler}\n"
        "What is the code word from the first line? Reply with it only."
    )
    print("1. context (code word on line one of a long prompt)")
    for model in (BASE_MODEL, DERIVED_MODEL):
        got = ask(model, long_prompt, reasoning_effort="none")
        kept = CODE_WORD in got["answer"]
        print(f"   {model:<16} kept_first_line={kept}  {got}")

    print("2. thinking (tools attached, short question)")
    question = "What is 17 + 26? Reply with the number only."
    for label, extra in (
        ("field not sent", {}),
        ('reasoning "none"', {"reasoning_effort": "none"}),
    ):
        got = ask(DERIVED_MODEL, question, tools=mail_tools.SCHEMAS, **extra)
        print(f"   {label:<16} {got}")


if __name__ == "__main__":
    sys.exit(main())
