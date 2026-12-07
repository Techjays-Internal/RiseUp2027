"""Framework spike: OpenAI Agents SDK on Chat Completions (no Responses API) through subAPI.

Run: uv run --extra spikes python spikes/spike_agents_sdk.py
Luna suggests, the geometry code checks: every tool runs through luna.tools.call, so submit_options re-verifies.
"""
import asyncio
import json
import sys
import time

from agents import (Agent, FunctionTool, OpenAIChatCompletionsModel, RunHooks, Runner, ToolsToFinalOutputResult,
                    set_tracing_disabled)
from agents.exceptions import MaxTurnsExceeded
from openai import AsyncOpenAI

from luna import tools as luna_tools
from luna.config import SYSTEM_PROMPT, settings
from luna.trace import Tracer, new_run_id

REQUEST, SCENE = "Fix clash C1", "S01"
set_tracing_disabled(True)  # no export to OpenAI's trace backend
cfg = settings()
session = luna_tools.Session.for_scene(SCENE)
tracer = Tracer(new_run_id(SCENE, "spike-sdk"), SCENE, "spike-sdk", REQUEST, cfg.model)
client = AsyncOpenAI(base_url=cfg.base_url, api_key=cfg.api_key, max_retries=0, timeout=cfg.timeout_s)


class Hooks(RunHooks):
    step, t0 = 0, 0.0

    async def on_llm_start(self, ctx, agent, system_prompt, input_items):
        self.t0 = time.perf_counter()

    async def on_llm_end(self, ctx, agent, response):
        self.step += 1
        calls = [i.name for i in response.output if getattr(i, "type", "") == "function_call"]
        text = " ".join(c.text for i in response.output if getattr(i, "type", "") == "message" for c in i.content
                        if hasattr(c, "text"))
        tracer.model_call(self.step, int((time.perf_counter() - self.t0) * 1000), response.usage.input_tokens,
                          response.usage.output_tokens, calls, text)


hooks = Hooks()


def luna_tool(schema: dict) -> FunctionTool:
    fn = schema["function"]

    async def invoke(ctx, args_json: str) -> str:
        t0 = time.perf_counter()
        result = luna_tools.call(session, fn["name"], args_json)
        tracer.tool_call(hooks.step, fn["name"], args_json, result, int((time.perf_counter() - t0) * 1000))
        return json.dumps(result)

    return FunctionTool(name=fn["name"], description=fn["description"], params_json_schema=fn["parameters"],
                        on_invoke_tool=invoke, strict_json_schema=False,
                        needs_approval=fn["name"] == "submit_options")  # human gate before the final step


def stop_when_submitted(ctx, results) -> ToolsToFinalOutputResult:
    return ToolsToFinalOutputResult(is_final_output=session.done, final_output=session.submission)


agent = Agent(name="Luna", instructions=SYSTEM_PROMPT,
              model=OpenAIChatCompletionsModel(model=cfg.model, openai_client=client),
              tools=[luna_tool(s) for s in luna_tools.schemas(["inspect_clash", "try_fix", "submit_options"])],
              tool_use_behavior=stop_when_submitted)


async def main() -> None:
    t0, reason = time.perf_counter(), None
    try:
        result = await Runner.run(agent, REQUEST, max_turns=cfg.max_steps, hooks=hooks)
        while result.interruptions:  # paused on needs_approval; RunState is serialisable (to_json / from_json)
            state = result.to_state()
            for item in result.interruptions:
                print("  ⏸ approval:", item.name, str(item.arguments)[:200])
                answer = input("  confirm submit? [yes/no] ") if sys.stdin.isatty() else "yes"
                state.approve(item) if answer.strip() == "yes" else state.reject(item)
            result = await Runner.run(agent, state, max_turns=cfg.max_steps, hooks=hooks)
        usage = result.context_wrapper.usage  # run-level totals, also exposed by the SDK
        print("sdk_usage requests", usage.requests, "in", usage.input_tokens, "out", usage.output_tokens)
    except MaxTurnsExceeded:
        reason = "max_steps"
    reason = reason or ("submitted" if session.done else "no_submission")
    tracer.end((session.submission or {}).get("verdict"), reason, hooks.step)
    print("wall_s", round(time.perf_counter() - t0, 1))
    print("submission", json.dumps(session.submission, indent=1))


if __name__ == "__main__":
    asyncio.run(main())
