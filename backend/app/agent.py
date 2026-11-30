"""The agent. This is the part you grow during the bootcamp.

Right now it's a single LLM call. Add tools, retrieval, multi-step loops,
evals, etc. here — the HTTP layer in main.py stays the same.
"""

from openai import OpenAI

from .config import settings

client = OpenAI(base_url=settings.openai_base_url, api_key=settings.subapi_api_key)

SYSTEM_PROMPT = "You are agent-forge, a helpful assistant built for the Rise Up bootcamp."


def run_agent(messages: list[dict]) -> str:
    """Take a list of {role, content} messages and return the assistant's reply."""
    completion = client.chat.completions.create(
        model=settings.model,
        messages=[{"role": "system", "content": SYSTEM_PROMPT}, *messages],
    )
    return completion.choices[0].message.content or ""
