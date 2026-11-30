"""
pydantic_ai_spike.py: framework spike #1 (time-boxed, throwaway-quality code).

QUESTION THIS SPIKE ANSWERS
    "If Pydantic AI runs the loop for us, how much of raw_loop.py disappears,
     and does it work against subAPI?"

WHAT THE FRAMEWORK DOES FOR US (compare with agent/raw_loop.py)
    - the whole for-loop: ask model -> run tools -> feed results back -> repeat
    - converting reply objects to messages and matching tool_call_ids
    - parsing + validating tool arguments (from the Python type hints)
    - the step limit (UsageLimits(request_limit=10))
    - token counting across the run (result.usage())

RUN (from the insightpilot folder, subAPI running in WSL)
    python spikes/pydantic_ai_spike.py "What was net revenue by region last quarter?"
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "agent"))          # reuse our tools + prompt unchanged

from dotenv import load_dotenv
from pydantic_ai import Agent, Tool, UsageLimits
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider

import tools as T
from raw_loop import SYSTEM_PROMPT

load_dotenv(ROOT / ".env")

model = OpenAIChatModel(
    os.getenv("LLM_MODEL", "claude"),
    provider=OpenAIProvider(base_url=os.getenv("LLM_BASE_URL"), api_key=os.getenv("LLM_API_KEY")),
)

# Same descriptions the raw loop sends, so the comparison is fair.
desc = {s["name"]: s["description"] for s in T.TOOL_SCHEMAS}
agent = Agent(
    model,
    instructions=SYSTEM_PROMPT,
    # strict=False: subAPI only *emulates* tool calling and rejects OpenAI "strict" schemas.
    tools=[Tool(fn, description=desc[fn.__name__], strict=False)
           for fn in (T.list_tables, T.describe_table, T.get_metric_definitions, T.run_sql)],
)

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was net revenue by region last quarter?"
    t0 = time.perf_counter()
    result = agent.run_sync(q, usage_limits=UsageLimits(request_limit=10))
    print(result.output)
    u = result.usage()
    print(f"\n--- {u.requests} model calls, {u.tool_calls} tool calls, "
          f"{u.input_tokens + u.output_tokens} tokens, {time.perf_counter() - t0:.1f}s")
    # The full step-by-step history the framework kept for us (this is our trace source):
    for m in result.all_messages():
        for p in m.parts:
            kind = type(p).__name__
            if kind in ("ToolCallPart",):
                print(f"  call   {p.tool_name}({str(p.args)[:110]})")
            elif kind == "ToolReturnPart":
                print(f"  return {p.tool_name} -> {str(p.content)[:80]}")
