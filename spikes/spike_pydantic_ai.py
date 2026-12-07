"""10-minute check: does Pydantic AI's OpenAIChatModel + OpenAIProvider(base_url=...) work with subAPI?

Exercises one real tool call (inspect_clash) plus structured output, which Pydantic AI implements as an extra
"final_result" tool call, so it also tests the gateway's emulated tool calling.
Run: uv run --extra spikes python spikes/spike_pydantic_ai.py
"""
import json
import os
import time

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")  # it prints a large observability banner otherwise

from openai import AsyncOpenAI
from pydantic import BaseModel
from pydantic_ai import Agent, RunContext
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.usage import UsageLimits

from luna import tools as luna_tools
from luna.config import settings

cfg = settings()
client = AsyncOpenAI(base_url=cfg.base_url, api_key=cfg.api_key, max_retries=0, timeout=cfg.timeout_s)
model = OpenAIChatModel(cfg.model, provider=OpenAIProvider(openai_client=client))


class ClashBrief(BaseModel):
    clash_id: str
    service_element: str
    structure_element: str
    room_below_service_mm: int


agent = Agent(model, deps_type=luna_tools.Session, output_type=ClashBrief,
              instructions="Call inspect_clash once, then return the brief. Sizes are integer millimetres.")


@agent.tool
def inspect_clash(ctx: RunContext[luna_tools.Session], clash_id: str) -> str:
    """Details of one clash: both elements, rules, void limits, nearby elements and hints."""
    return json.dumps(luna_tools.call(ctx.deps, "inspect_clash", {"clash_id": clash_id}))


if __name__ == "__main__":
    t0 = time.perf_counter()
    result = agent.run_sync("Brief me on clash C1", deps=luna_tools.Session.for_scene("S01"),
                            usage_limits=UsageLimits(request_limit=4))
    print("wall_s", round(time.perf_counter() - t0, 1), "usage", result.usage)
    print("tool calls:", [p.tool_name for m in result.all_messages() for p in m.parts if p.part_kind == "tool-call"])
    print("output", result.output)
