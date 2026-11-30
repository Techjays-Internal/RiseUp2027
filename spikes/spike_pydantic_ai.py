"""Spike: the loop plus one tool on PydanticAI, against SubAPI.

    .venv\\Scripts\\python spikes\\spike_pydantic_ai.py
"""
import sys
import time
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic_ai import Agent, Tool
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from finance_agent.config import get_settings

settings = get_settings()
saved = []


def add_transaction(amount: float, type: Literal["expense", "income"], category: str) -> str:
    """Save one expense or income."""
    saved.append((amount, type, category))
    return f"ok: saved {type} of {amount} under {category}"


model = OpenAIChatModel(settings.model, provider=OpenAIProvider(base_url=settings.base_url, api_key=settings.api_key))
agent = Agent(
    model,
    instructions="You record personal spending. Call add_transaction, then confirm in one sentence.",
    # SubAPI rejects function.strict=true, which PydanticAI sends by default.
    tools=[Tool(add_transaction, strict=False)],
)

started = time.perf_counter()
result = agent.run_sync("spent 200 on lunch", usage_limits=UsageLimits(request_limit=6))
print("answer :", result.output)
print("saved  :", saved)
print("seconds:", round(time.perf_counter() - started, 1))
print("usage  :", result.usage())
for message in result.all_messages():
    print("message:", type(message).__name__, [type(p).__name__ for p in message.parts])
