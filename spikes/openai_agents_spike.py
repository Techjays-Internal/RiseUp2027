"""Framework spike: OpenAI Agents SDK (time-boxed, 2 h). Same tools and instructions as the raw loop.

Run:  python spikes/openai_agents_spike.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from agents import Agent, OpenAIChatCompletionsModel, Runner, function_tool, set_tracing_disabled
from agents.items import ToolCallItem
from dotenv import load_dotenv
from openai import AsyncOpenAI

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
import tools  # noqa: E402
from prompts import SYSTEM_PROMPT  # noqa: E402
from raw_loop import parse_findings  # noqa: E402

load_dotenv(ROOT / ".env")
# The SDK uploads traces to OpenAI by default. There is no OpenAI key here and data must stay local.
set_tracing_disabled(True)

client = AsyncOpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                     max_retries=0, timeout=180)
agent = Agent(
    name="LLM Spend Auditor",
    # No output_type: on Chat Completions the SDK would send response_format together with tools,
    # which subAPI does not support. So the answer is free text + a JSON block, like the raw loop.
    instructions=SYSTEM_PROMPT,
    model=OpenAIChatCompletionsModel(model=os.getenv("LLM_MODEL", "claude"), openai_client=client),
    tools=[function_tool(fn, strict_mode=False) for fn in tools.TOOLS.values()],
)

if __name__ == "__main__":
    question = sys.argv[1] if len(sys.argv) > 1 else "Where are we wasting money on LLM calls?"
    t0 = time.perf_counter()
    result = Runner.run_sync(agent, question, max_turns=12)
    elapsed = time.perf_counter() - t0

    for item in result.new_items:
        if isinstance(item, ToolCallItem):
            print(f"  tool: {item.raw_item.name}({item.raw_item.arguments})")
    print("\n" + result.final_output)
    for f in parse_findings(result.final_output) or []:
        print(f"  {f['feature']:<18} {f['waste_type']:<16} ${f['waste_usd']:,.2f}")
    u = result.context_wrapper.usage
    print(f"\n--- {u.requests} model calls | {u.input_tokens}+{u.output_tokens} tokens | {elapsed:.1f}s")
