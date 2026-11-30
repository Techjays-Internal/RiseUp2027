"""Engine 3: the same agent on the OpenAI Agents SDK. A comparison spike, not the chosen engine.

The SDK owns the loop. This file only tells it: which tools exist, that a tool must be called
every turn, and that the run ends when the desk has accepted a report.

Three things the gateway forced (see DECISIONS.md):
  - tool schemas must not be "strict", the gateway refuses strict function calling
  - the model must be the Chat Completions kind, the gateway has no Responses API
  - tracing is switched off, the SDK would otherwise send run traces to an outside service
"""
from __future__ import annotations

import asyncio
import json
import os
import time

from agents import (Agent, FunctionTool, ModelSettings, OpenAIChatCompletionsModel, RunHooks, Runner,
                    ToolsToFinalOutputResult, set_tracing_disabled)
from agents.exceptions import MaxTurnsExceeded
from openai import AsyncOpenAI

from . import prompts
from .desk import TOOLS

MAX_STEPS = 18   # same cap as the other two engines

set_tracing_disabled(True)


class TraceHooks(RunHooks):
    """Write one trace line per model call, with tokens and latency, like the other engines."""

    def __init__(self, tracer):
        self.tracer = tracer
        self.t0 = 0.0

    async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:
        self.t0 = time.time()

    async def on_llm_end(self, context, agent, response) -> None:
        u = response.usage
        calls = [getattr(o, "name", None) for o in response.output if getattr(o, "type", "") == "function_call"]
        self.tracer.log("model", "decide", {"tool_calls": calls},
                        {"prompt_tokens": u.input_tokens, "completion_tokens": u.output_tokens, "cached_tokens": 0},
                        int((time.time() - self.t0) * 1000))


def build(desk, tracer) -> tuple[Agent, AsyncOpenAI]:
    def make(spec: dict) -> FunctionTool:
        name = spec["function"]["name"]

        async def invoke(ctx, args_json: str) -> str:
            try:
                args = json.loads(args_json or "{}")
            except json.JSONDecodeError:
                args = {}
            result = desk.call(name, args if isinstance(args, dict) else {})
            tracer.log("tool", name, result)
            return json.dumps(result, ensure_ascii=False)

        return FunctionTool(name=name, description=spec["function"]["description"],
                            params_json_schema=spec["function"]["parameters"], on_invoke_tool=invoke,
                            strict_json_schema=False)

    def stop_when_accepted(context, tool_results) -> ToolsToFinalOutputResult:
        # The run ends only when the desk accepted a report (or stopped the run itself).
        return ToolsToFinalOutputResult(is_final_output=desk.finished, final_output=desk.stop_reason or None)

    client = AsyncOpenAI(base_url=os.environ.get("OPENAI_BASE_URL", "http://127.0.0.1:8787/v1"),
                         api_key=os.environ.get("OPENAI_API_KEY", "local-dev"))
    model = OpenAIChatCompletionsModel(model=os.environ.get("OPENAI_MODEL", "claude"), openai_client=client)
    agent = Agent(name="story-check", instructions=prompts.SYSTEM, model=model,
                  tools=[make(s) for s in TOOLS], tool_use_behavior=stop_when_accepted,
                  reset_tool_choice=False,   # keep "must call a tool" on every turn, not only the first
                  model_settings=ModelSettings(tool_choice="required", parallel_tool_calls=False))
    return agent, client


def run(desk, tracer, max_steps: int = MAX_STEPS) -> None:
    async def go() -> None:
        agent, client = build(desk, tracer)
        try:
            await Runner.run(agent, prompts.user(desk.topic), max_turns=max_steps, hooks=TraceHooks(tracer))
        finally:
            # Close the HTTP client inside the event loop. Left to garbage collection it is closed
            # after the loop has gone, which prints "Event loop is closed" on Windows.
            await client.close()

    try:
        asyncio.run(go())
    except MaxTurnsExceeded:
        desk.force_stop(f"max steps ({max_steps}) reached")
        tracer.log("guard", "max_steps", f"stopped after {max_steps} steps")
    except Exception as e:  # a model or gateway failure must end the run with a reason, not a stack trace
        tracer.log("error", "model", f"{type(e).__name__}: {e}"[:300])
        desk.force_stop(f"model error: {type(e).__name__}: {e}"[:200])
    if not desk.finished:
        desk.force_stop("the SDK ended the run before a report was accepted")
        tracer.log("guard", "stop", desk.stop_reason)
