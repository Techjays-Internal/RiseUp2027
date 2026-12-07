"""Framework spike: PydanticAI (time-boxed, 2 h). Same tools and instructions as the raw loop.

Run (Windows or WSL):  python spikes/pydantic_ai_spike.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel
from pydantic_ai import Agent
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import tools  # noqa: E402
from prompts import AUDITOR_INSTRUCTIONS  # noqa: E402

load_dotenv(ROOT / ".env")
os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")


class Finding(BaseModel):
    feature: str
    waste_type: Literal["overkill_model", "no_prompt_cache", "retry_storm"]
    waste_usd: float
    fix: str


class Report(BaseModel):
    summary: str
    findings: list[Finding]


model = OpenAIChatModel(
    os.getenv("LLM_MODEL", "claude"),
    provider=OpenAIProvider(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"]),
)
agent = Agent(
    model,
    instructions=AUDITOR_INSTRUCTIONS,
    output_type=Report,  # typed, validated output: no JSON-block parsing
    tools=[tools.get_spend_summary, tools.get_call_stats, tools.get_pricing,
           tools.estimate_savings, tools.create_ticket],  # schemas generated from signatures + docstrings
)

if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "Where are we wasting money on LLM calls?"
    t0 = time.perf_counter()
    result = agent.run_sync(question, usage_limits=UsageLimits(request_limit=12))
    elapsed = time.perf_counter() - t0

    for msg in result.all_messages():
        if isinstance(msg, ModelResponse):
            for part in msg.parts:
                if isinstance(part, ToolCallPart):
                    print(f"  tool: {part.tool_name}({part.args})")
    print("\n" + result.output.summary)
    for f in result.output.findings:
        print(f"  {f.feature:<18} {f.waste_type:<16} ${f.waste_usd:,.2f}")
    u = result.usage
    print(f"\n--- {u.requests} model calls | {u.input_tokens}+{u.output_tokens} tokens | {elapsed:.1f}s")
