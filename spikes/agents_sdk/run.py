"""Spike 1: OpenAI Agents SDK. Usage: python -m spikes.agents_sdk.run <case.json> [--approve|--deny]

Tools are adapted generically from our registry (same schema, same call_tool validation).
Refunds over the limit pause the run via needs_approval; the human decision is then handed
to our own approver hook so issue_refund records it exactly as the raw loop does.
"""

import asyncio
import json
import time

from agents import (Agent, FunctionTool, ModelSettings, RunContextWrapper, RunHooks, Runner, RunState,
                    StopAtTools, set_tracing_disabled)
from agents.models.openai_chatcompletions import OpenAIChatCompletionsModel
from openai import AsyncOpenAI

from spikes.common import Run, finish, logging_http_client, parse_args, refund_needs_approval, start_run
from support_resolver.agent.prompt import SYSTEM_PROMPT, user_message
from support_resolver.config import load_settings
from support_resolver.tools import REGISTRY, call_tool

set_tracing_disabled(True)  # nothing goes to OpenAI's trace backend


def adapt(name: str) -> FunctionTool:
    t = REGISTRY[name]

    async def invoke(tc, args_json: str) -> str:
        return json.dumps(call_tool(name, args_json, tc.context.ctx), default=str)

    approval = None
    if name == "issue_refund":
        async def approval(rc: RunContextWrapper, params: dict, call_id: str) -> bool:
            return refund_needs_approval(rc.context.ctx, params)

    return FunctionTool(name=t.name, description=t.description, params_json_schema=t.parameters,
                        on_invoke_tool=invoke, strict_json_schema=False,
                        needs_approval=approval or False)


class TraceHooks(RunHooks):
    """Writes the same JSONL events as loop_raw via the SDK's lifecycle hooks."""

    def __init__(self, run: Run):
        self.run, self.step, self._t = run, 0, {}

    async def on_llm_start(self, context, agent, system_prompt, input_items):
        self._t["llm"] = time.perf_counter()

    async def on_llm_end(self, context, agent, response):
        self.step += 1
        u = response.usage
        calls = [{"name": getattr(o, "name", None), "arguments": getattr(o, "arguments", None)}
                 for o in response.output if getattr(o, "type", "") == "function_call"]
        self.run.tracer.event("model_call", step=self.step,
                              latency_ms=round((time.perf_counter() - self._t["llm"]) * 1000),
                              prompt_tokens=u.input_tokens, completion_tokens=u.output_tokens, tool_calls=calls)

    async def on_tool_start(self, context, agent, tool):
        self._t[getattr(context, "tool_call_id", tool.name)] = time.perf_counter()

    async def on_tool_end(self, context, agent, tool, result):
        key = getattr(context, "tool_call_id", tool.name)
        self.run.tracer.event("tool_call", step=self.step, name=tool.name,
                              args=getattr(context, "tool_arguments", None),
                              result=json.loads(result) if isinstance(result, str) else result,
                              latency_ms=round((time.perf_counter() - self._t.pop(key, time.perf_counter())) * 1000))


class Deps:
    def __init__(self, ctx):
        self.ctx = ctx


async def main() -> None:
    a = parse_args()
    settings = load_settings()
    run = start_run("agents_sdk", a.case, a.decision)
    client = AsyncOpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0,
                         http_client=logging_http_client("agents_sdk"))
    agent = Agent[Deps](
        name="support", instructions=SYSTEM_PROMPT,
        model=OpenAIChatCompletionsModel(model=settings.model, openai_client=client),
        model_settings=ModelSettings(),
        tools=[adapt(n) for n in ("get_order", "check_refund_eligibility", "issue_refund", "send_reply")],
        tool_use_behavior=StopAtTools(stop_at_tool_names=["send_reply"]),
    )
    deps, hooks = Deps(run.ctx), TraceHooks(run)
    result = await Runner.run(agent, user_message(run.ticket), context=deps, hooks=hooks, max_turns=10)

    paused = 0
    while result.interruptions:
        paused += 1
        blob = result.to_state().to_string()  # what Week 2 would persist between the pause and the decision
        # Resume from the serialised blob, as a separate process would; context is supplied again.
        state = await RunState.from_string(agent, blob, context_override=deps)
        for item in state.get_interruptions():
            run.tracer.event("approval_pause", tool=item.name, arguments=item.arguments, state_bytes=len(blob))
            if a.decision is None:
                continue
            # Hand the human decision to our tool so it records it in approval_requests, then let it run.
            run.ctx.approver = lambda req, d=a.decision: d
            state.approve(item)
        if a.decision is None:
            run.ctx.actions.append({"type": "pending_approval"})
            finish(run, "pending_approval", paused=paused)
            return
        result = await Runner.run(agent, state, context=deps, hooks=hooks, max_turns=10)

    finish(run, "final" if any(x["type"] == "reply" for x in run.ctx.actions) else "no_reply", paused=paused)


if __name__ == "__main__":
    asyncio.run(main())
