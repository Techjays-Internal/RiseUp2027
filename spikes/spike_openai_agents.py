"""Spike: the loop plus one tool on the OpenAI Agents SDK, against SubAPI.

    .venv\\Scripts\\python spikes\\spike_openai_agents.py
"""
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
from openai import AsyncOpenAI

from finance_agent.config import get_settings

settings = get_settings()
set_tracing_disabled(True)  # otherwise the SDK tries to upload traces to OpenAI

saved = []


@function_tool(strict_mode=os.getenv("SPIKE_STRICT", "0") == "1")
def add_transaction(amount: float, type: str, category: str) -> str:
    """Save one expense or income. type is 'expense' or 'income'."""
    saved.append((amount, type, category))
    return f"ok: saved {type} of {amount} under {category}"


client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=150)
agent = Agent(
    name="finance",
    instructions="You record personal spending. Call add_transaction, then confirm in one sentence.",
    tools=[add_transaction],
    model=OpenAIChatCompletionsModel(model=settings.model, openai_client=client),
)

started = time.perf_counter()
result = Runner.run_sync(agent, "spent 200 on lunch", max_turns=6)
print("answer :", result.final_output)
print("saved  :", saved)
print("seconds:", round(time.perf_counter() - started, 1))
for response in result.raw_responses:
    print("usage  :", response.usage.input_tokens, "in /", response.usage.output_tokens, "out")
for item in result.new_items:
    print("item   :", type(item).__name__)
