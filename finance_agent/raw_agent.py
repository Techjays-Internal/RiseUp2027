"""The agent loop written by hand, with no framework.

model call -> tool calls -> tool results -> repeat, until the model answers in
plain text or the step limit is reached.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass

from .llm import LLMError, chat
from .prompt import system_prompt
from .tools import TOOL_SCHEMAS, ToolContext, execute_tool
from .trace import Trace

HISTORY_TURNS = 6  # SubAPI resends the whole conversation each call, so keep it short


@dataclass
class RunResult:
    answer: str
    stopped: str  # "done", "max_steps" or "error"
    trace: Trace


def run(user_message: str, ctx: ToolContext, settings, history: list[dict] | None = None,
        llm=chat, echo: bool = True) -> RunResult:
    history = (history or [])[-HISTORY_TURNS:]
    trace = Trace(agent="raw", model=settings.model, user_message=user_message, echo=echo)

    # Amounts may only come from what the user typed (this turn or recent ones).
    ctx.ground(user_message)
    for turn in history:
        if turn["role"] == "user":
            ctx.ground(turn["content"])

    messages = [{"role": "system", "content": system_prompt(ctx.today)}, *history,
                {"role": "user", "content": user_message}]

    for _ in range(settings.max_steps):
        try:
            message, usage, latency_ms = llm(settings, messages, TOOL_SCHEMAS)
        except LLMError as exc:
            trace.error(str(exc))
            answer = f"I could not reach the model, so nothing was done. ({exc})"
            trace.finish(answer, "error")
            return RunResult(answer, "error", trace)

        tool_calls = message.get("tool_calls") or []
        trace.model_call(latency_ms, usage, message.get("content"),
                         [{"name": c["function"]["name"], "arguments": c["function"].get("arguments")}
                          for c in tool_calls])

        if not tool_calls:
            answer = (message.get("content") or "").strip() or "(The model returned an empty answer.)"
            trace.finish(answer, "done")
            return RunResult(answer, "done", trace)

        messages.append({"role": "assistant", "content": message.get("content"), "tool_calls": tool_calls})
        for call in tool_calls:
            name = call["function"]["name"]
            started = time.perf_counter()
            args, result = execute_tool(ctx, name, call["function"].get("arguments"))
            trace.tool_call(name, args, result, int((time.perf_counter() - started) * 1000))
            messages.append({"role": "tool", "tool_call_id": call.get("id", name),
                             "content": json.dumps(result, ensure_ascii=False)})

    answer = (f"I stopped after {settings.max_steps} steps without finishing. "
              "Anything already recorded is listed in the trace.")
    trace.finish(answer, "max_steps")
    return RunResult(answer, "max_steps", trace)
