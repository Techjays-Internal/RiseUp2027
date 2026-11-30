"""Engine 1: the agent loop written by hand, no framework.

model call -> tool call -> tool result -> repeat, until the report is accepted or a cap is hit.
"""
from __future__ import annotations

import json

from . import llm
from .desk import TOOLS
from . import prompts

# Room for 5 searches + 6 reads + 3 finish attempts + a few rejected calls.
MAX_STEPS = 18


def run(desk, tracer, max_steps: int = MAX_STEPS) -> None:
    messages = [{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": prompts.user(desk.topic)}]
    for _ in range(max_steps):
        try:
            r = llm.chat(messages, tools=TOOLS, tool_choice="required")
        except llm.LLMError as e:
            tracer.log("error", "model", str(e))
            desk.force_stop(f"model error: {e}")
            return
        tracer.log("model", "decide", {"tool_calls": [c["name"] for c in r["tool_calls"]],
                                       "args": [c["args"] for c in r["tool_calls"]]}, r["usage"], r["latency_ms"])
        if not r["tool_calls"]:
            messages.append({"role": "assistant", "content": r["content"] or ""})
            messages.append({"role": "user", "content": "Reply with a tool call."})
            continue
        messages.append(r["message"])
        for tc in r["tool_calls"]:
            result = desk.call(tc["name"], tc["args"])
            tracer.log("tool", tc["name"], result)
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, ensure_ascii=False)})
        if desk.finished:
            return
    desk.force_stop(f"max steps ({max_steps}) reached")
    tracer.log("guard", "max_steps", f"stopped after {max_steps} steps")
