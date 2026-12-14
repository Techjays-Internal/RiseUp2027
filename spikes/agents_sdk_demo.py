"""Spike: the demo agent on the OpenAI Agents SDK, talking to the local subAPI gateway.

Not part of the product. It reuses the repo's three tools, system prompt, answer schema
and guardrails, and swaps only the loop (agent/core.py + graph.py) for the SDK's Runner.
Set up a separate venv (see spikes/requirements-spike.txt), start subAPI, then:

    python -m spikes.agents_sdk_demo "Weather in Chennai on 2026-11-20?" --as-of 2026-11-18
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import time
from typing import Any

from agents import (
    Agent,
    FunctionTool,
    OpenAIChatCompletionsModel,
    RunContextWrapper,
    Runner,
    set_tracing_disabled,
)
from openai import AsyncOpenAI

from agent.guards import read_limits
from agent.llm import SUBAPI_BASE_URL, SUBAPI_MODEL
from agent.output import AnswerError, apply_guardrails, extract_json, validate
from agent.prompts import system_prompt
from agent.store import default_store
from agent.tools import TOOL_SCHEMAS, ToolContext, run_tool

# The SDK's tracing uploads spans to OpenAI's platform by default; the gateway is local and
# there is no OpenAI key, so turn it off. Per-call timing is collected below instead.
set_tracing_disabled(True)


def make_tool(schema: dict, forecasts: dict[str, dict], calls: list[dict]) -> FunctionTool:
    """Wrap one repo tool schema as an SDK FunctionTool that runs through `run_tool`.

    `run_tool` keeps the repo's argument checks, limits and error results, so a bad call
    comes back to the model as an error result exactly as it does in the two engines.

    Args:
        schema: One entry of agent.tools.TOOL_SCHEMAS.
        forecasts: Filled with each good get_forecast result, keyed by date (for guardrails).
        calls: Filled with one record per tool call (name, args, error, latency).

    Returns:
        The tool, ready for `Agent(tools=[...])`.
    """
    name = schema["name"]

    async def invoke(wrapper: RunContextWrapper[ToolContext], raw_args: str) -> str:
        args = json.loads(raw_args or "{}")
        result, is_error, ms = run_tool(wrapper.context, name, args)
        calls.append({"tool": name, "args": args, "error": is_error, "ms": round(ms, 1)})
        if name == "get_forecast" and not is_error:
            forecasts[result["date"]] = result
        return json.dumps(result)

    return FunctionTool(
        name=name,
        description=schema["description"],
        params_json_schema=schema["input_schema"],
        on_invoke_tool=invoke,
        # subAPI answers 400 to function.strict=true (only emulated tool calling), so send
        # strict false, as agent/llm.py does; run_tool checks the arguments instead.
        strict_json_schema=False,
    )


async def ask(question: str, as_of: dt.date) -> dict[str, Any]:
    """Run one question through the SDK and return the answer plus spike measurements."""
    forecasts: dict[str, dict] = {}
    calls: list[dict] = []
    client = AsyncOpenAI(base_url=SUBAPI_BASE_URL, api_key="local-dev")  # no real key needed
    agent = Agent(
        name="chennai-forecast-corrector",
        instructions=system_prompt(as_of),
        model=OpenAIChatCompletionsModel(model=SUBAPI_MODEL, openai_client=client),
        tools=[make_tool(s, forecasts, calls) for s in TOOL_SCHEMAS],
    )
    ctx = ToolContext(store=default_store(), as_of=as_of)
    start = time.perf_counter()
    # The SDK's only loop guard is max_turns; give it the repo's turn limit (AGENT_MAX_TURNS).
    # Tool-call, token, wall-clock and repeat-call limits (agent/guards.py) do not apply.
    max_turns = read_limits().max_turns
    result = await Runner.run(agent, question, context=ctx, max_turns=max_turns)
    seconds = time.perf_counter() - start

    # The SDK hands back free text; schema check and guardrails are still ours to call.
    # There is no built-in repair turn here: a bad answer is reported, not retried.
    notes: list[str] = []
    try:
        answer = validate(extract_json(str(result.final_output)))
        answer, notes = apply_guardrails(answer, forecasts)
        schema_ok = True
    except AnswerError as exc:
        answer, schema_ok = {"status": "error", "problem": str(exc)}, False

    usage = [r.usage for r in result.raw_responses]
    return {
        "answer": answer,
        "schema_ok": schema_ok,
        "guardrail_notes": notes,
        "model_calls": len(result.raw_responses),
        "tool_calls": calls,
        "input_tokens": sum(u.input_tokens for u in usage),
        "output_tokens": sum(u.output_tokens for u in usage),
        "seconds": round(seconds, 1),
    }


def main() -> None:
    """Parse the command line, run the question and print the result as JSON."""
    p = argparse.ArgumentParser(description="Agents SDK spike over subAPI")
    p.add_argument("question")
    p.add_argument("--as-of", type=dt.date.fromisoformat, required=True)
    args = p.parse_args()
    print(json.dumps(asyncio.run(ask(args.question, args.as_of)), indent=2))


if __name__ == "__main__":
    main()
