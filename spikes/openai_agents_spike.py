"""Spike: the GST agent loop on the OpenAI Agents SDK (same tools + prompt as graph.py).

Run:  .venv/bin/python spikes/openai_agents_spike.py [question ...]
"""

import asyncio
import json
import sys
import time
from pathlib import Path

from agents import (
    Agent,
    FunctionTool,
    MaxTurnsExceeded,
    ModelSettings,
    OpenAIChatCompletionsModel,
    Runner,
    set_tracing_disabled,
)
from openai import AsyncOpenAI

from gst_recon import config
from gst_recon.agent.toolkit import SYSTEM_PROMPT, Toolkit

set_tracing_disabled(True)  # no OpenAI key -> no trace export


def make_tools(toolkit: Toolkit) -> list[FunctionTool]:
    def build(name, schema, desc):
        async def invoke(ctx, args_json: str) -> str:
            return toolkit.call(name, json.loads(args_json or "{}"))

        return FunctionTool(
            name=name,
            description=desc,
            params_json_schema=schema.model_json_schema(),
            on_invoke_tool=invoke,
            strict_json_schema=False,  # keep the Pydantic schema as-is
        )

    return [build(n, s, d) for n, (s, d) in toolkit.SPECS.items()]


def build_agent(toolkit: Toolkit) -> Agent:
    client = AsyncOpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY, timeout=180)
    model = OpenAIChatCompletionsModel(model=config.model_for().split(":", 1)[-1], openai_client=client)
    return Agent(
        name="gst-recon",
        instructions=SYSTEM_PROMPT,
        model=model,
        tools=make_tools(toolkit),
        # gateway rejects sampling params and parallel_tool_calls=true
        model_settings=ModelSettings(parallel_tool_calls=False),
    )


async def run(question: str, data_dir: Path) -> dict:
    toolkit = Toolkit(data_dir, config.MATCH_TOLERANCE)
    t0 = time.time()
    try:
        res = await Runner.run(build_agent(toolkit), question, max_turns=config.MAX_STEPS)
        answer, ok, items, calls = res.final_output, True, res.new_items, len(res.raw_responses)
    except MaxTurnsExceeded as e:
        answer, ok, items, calls = f"Stopped: max turns ({e})", False, [], config.MAX_STEPS
    tools = [i.raw_item.name for i in items if i.type == "tool_call_item"]
    return {
        "q": question,
        "ok": ok,
        "model_calls": calls,
        "tool_calls": tools,
        "latency_s": round(time.time() - t0, 1),
        "answer": str(answer),
    }


async def main() -> None:
    qs = sys.argv[1:] or [
        "Is invoice XYZ/0002 matched?",
        "Which invoices need follow-up?",
        "Why does vendor MSE have issues?",
    ]
    for q in qs:
        try:
            r = await run(q, Path("out"))
        except Exception as e:  # surface gateway/SDK incompatibilities verbatim
            r = {"q": q, "ok": False, "error": f"{type(e).__name__}: {e}"[:500]}
        print(json.dumps({k: v for k, v in r.items() if k != "answer"}))
        print("   ", r.get("answer", "")[:400].replace("\n", "\n    "), "\n")


if __name__ == "__main__":
    asyncio.run(main())
