"""Hand-written agent loop, no framework: model call -> tool calls -> results -> repeat.

Kept on purpose as the Week 1 baseline the framework version is compared against.
"""

import json
import time
from dataclasses import dataclass, field

from support_resolver.agent.outcome import derive_outcome
from support_resolver.agent.prompt import SYSTEM_PROMPT, user_message
from support_resolver.config import Settings
from support_resolver.tools import ToolContext, call_tool, openai_tools
from support_resolver.tools.registry import ACT_TOOLS, ACT_WITH_REPLY, ALREADY_REPLIED
from support_resolver.trace.tracer import Tracer


@dataclass
class RunResult:
    run_id: str
    outcome: str
    stop_reason: str  # final | max_steps | no_reply | error
    steps: int
    reply: str | None
    actions: list[dict]
    totals: dict
    tools_called: list[str] = field(default_factory=list)


NUDGE = ("You have not replied to the customer yet. Call send_reply now with your message to the customer. "
         "This is the only way the customer sees a response.")


def _replied(ctx: ToolContext) -> bool:
    return any(a["type"] == "reply" for a in ctx.actions)


def _ms(start: float) -> int:
    return round((time.perf_counter() - start) * 1000)


def run_ticket(ticket: dict, ctx: ToolContext, settings: Settings, client, tracer: Tracer) -> RunResult:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message(ticket)},
    ]
    tools = openai_tools()
    tracer.event("run_start", ticket=ticket, model=settings.model, max_steps=settings.max_steps)
    stop_reason, error, step, nudged = "max_steps", None, 0, False

    for step in range(1, settings.max_steps + 1):
        t0 = time.perf_counter()
        try:
            resp = client.chat.completions.create(model=settings.model, messages=messages, tools=tools)
            choice = resp.choices[0]
            msg = choice.message
            calls = list(msg.tool_calls or [])
        except Exception as e:  # API failure or a malformed response
            stop_reason, error = "error", f"{type(e).__name__}: {e}"
            break
        usage = getattr(resp, "usage", None)
        tracer.event(
            "model_call", step=step, latency_ms=_ms(t0),
            prompt_tokens=getattr(usage, "prompt_tokens", 0), completion_tokens=getattr(usage, "completion_tokens", 0),
            finish_reason=choice.finish_reason, content=msg.content,
            tool_calls=[{"id": c.id, "name": c.function.name, "arguments": c.function.arguments} for c in calls],
        )

        assistant: dict = {"role": "assistant", "content": msg.content}
        if calls:
            assistant["tool_calls"] = [
                {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
                for c in calls
            ]
        messages.append(assistant)
        if not calls:
            # The model stopped without replying to the customer: nudge once, then fail the run.
            if nudged:
                stop_reason = "no_reply"
                break
            nudged = True
            messages.append({"role": "user", "content": NUDGE})
            continue

        reply_requested = any(c.function.name == "send_reply" for c in calls)
        for c in calls:
            t1 = time.perf_counter()
            if _replied(ctx):
                result = ALREADY_REPLIED
            elif reply_requested and c.function.name in ACT_TOOLS:
                result = ACT_WITH_REPLY
            else:
                result = call_tool(c.function.name, c.function.arguments, ctx)
            tracer.event("tool_call", step=step, name=c.function.name, args=c.function.arguments,
                         result=result, latency_ms=_ms(t1))
            messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result, default=str)})
        if _replied(ctx):
            stop_reason = "final"
            break

    replies = [a["message"] for a in ctx.actions if a["type"] == "reply"]
    outcome = derive_outcome(ctx.actions)
    totals = tracer.totals()
    end = {"outcome": outcome, "stop_reason": stop_reason, "steps": step, "actions": ctx.actions, "totals": totals}
    if error:
        end["error"] = error
    tracer.event("run_end", **end)
    return RunResult(tracer.run_id, outcome, stop_reason, step, replies[-1] if replies else None, ctx.actions, totals,
                     list(tracer.tool_names))
