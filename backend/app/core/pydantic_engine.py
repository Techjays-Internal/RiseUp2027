"""The same restock agent on Pydantic AI (the framework used in production).

Same tools (same Pydantic argument models, same ToolBox implementations and guardrails), same prompt.
Pydantic AI runs the loop; `finish` becomes the typed output, checked by an output validator that sends the
model back (ModelRetry) while items are still undecided. Per-step latency/tokens come from agent.iter().
"""

import time

from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry, RunContext
from pydantic_ai.capabilities import ProcessHistory
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ToolCallPart
from pydantic_ai.usage import UsageLimits

from .context import pydantic_history_processor
from .prompts import SYSTEM_PROMPT, task_prompt
from .tools import (AddRequestArgs, AddToCartArgs, CheckInventoryArgs, FinishArgs, MarkUnavailableArgs,
                    SearchProductsArgs, ToolBox)


class Done(BaseModel):
    summary: str = Field(description=FinishArgs.model_fields["summary"].description)


restock_agent = Agent(
    name="restock_agent",
    deps_type=ToolBox,
    output_type=Done,
    instructions=SYSTEM_PROMPT,
    retries=3,
    defer_model_check=True,
    capabilities=[ProcessHistory(pydantic_history_processor)],  # context compaction (core/context.py)
)


def _doc(model: type[BaseModel]) -> str:
    return " ".join((model.__doc__ or "").split())


async def check_inventory(ctx: RunContext[ToolBox]) -> dict:
    return await ctx.deps.call("check_inventory", {})


async def add_request(ctx: RunContext[ToolBox], args: AddRequestArgs) -> dict:
    return await ctx.deps.call("add_request", args.model_dump())


async def search_products(ctx: RunContext[ToolBox], args: SearchProductsArgs) -> dict:
    return await ctx.deps.call("search_products", args.model_dump())


async def add_to_cart(ctx: RunContext[ToolBox], args: AddToCartArgs) -> dict:
    return await ctx.deps.call("add_to_cart", args.model_dump())


async def mark_unavailable(ctx: RunContext[ToolBox], args: MarkUnavailableArgs) -> dict:
    return await ctx.deps.call("mark_unavailable", args.model_dump())


for _fn, _model in [(check_inventory, CheckInventoryArgs), (add_request, AddRequestArgs),
                    (search_products, SearchProductsArgs), (add_to_cart, AddToCartArgs),
                    (mark_unavailable, MarkUnavailableArgs)]:
    _fn.__doc__ = _doc(_model)
    restock_agent.tool(_fn)


@restock_agent.output_validator
async def _finish(ctx: RunContext[ToolBox], out: Done) -> Done:
    result = await ctx.deps.call("finish", {"summary": out.summary})
    if "error" in result:
        raise ModelRetry(result["error"])
    return out


async def run_pydantic(box: ToolBox, model, *, max_steps: int = 20) -> dict:
    steps = 0
    try:
        async with restock_agent.iter(task_prompt(box.message), deps=box, model=model,
                                      usage_limits=UsageLimits(request_limit=max_steps * 4)) as run:  # hard ceiling;
            # the real (item-scaled) step budget is box.check_budget below
            t = time.perf_counter()
            async for node in run:
                if Agent.is_model_request_node(node):
                    t = time.perf_counter()
                elif Agent.is_call_tools_node(node):
                    steps += 1
                    resp = node.model_response
                    calls = [p.tool_name if p.tool_name != "final_result" else "finish(final_result)"
                             for p in resp.parts if isinstance(p, ToolCallPart)]
                    text = " ".join(getattr(p, "content", "") for p in resp.parts if p.part_kind == "text") or None
                    box.trace.model(name=getattr(model, "model_name", "llm"), latency_ms=(time.perf_counter() - t) * 1000,
                                    input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                                    tool_calls=calls, text=text)
                    if box.halted or box.check_budget(steps, max_steps + 1):
                        break  # leaving iter() cancels the run cleanly; the trace records why
    except UsageLimitExceeded:
        box.halt(f"step budget used ({max_steps * 4} model turns, hard ceiling)")
    if box.finished:
        return {"reason": "finished", "steps": steps}
    if box.halted:
        return {"reason": f"halted: {box.halted}", "steps": steps}
    return {"reason": "stopped without finish", "steps": steps}
