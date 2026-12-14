"""The hand-written agent loop (no framework).

    messages = [system, user]
    repeat:
        compact old tool results if the context is over budget
        assistant = model(messages, tools)          # one model call
        stop if the step or cost budget is used up (clean halt, recorded in the trace)
        if no tool calls: nudge once, then stop
        for each tool call: result = toolbox.call()  # validated, timed out, retried, loop-guarded, traced
        stop when `finish` succeeded or a guard halted the run

Everything a framework would do is explicit here: tool schemas, argument parsing, error feedback to the model,
the step and cost budget, context compaction, token/latency/cost accounting.
"""

import json

from .context import compact_openai_messages
from .prompts import SYSTEM_PROMPT, task_prompt
from .tools import ToolBox, tool_specs


async def run_raw(box: ToolBox, policy, *, max_steps: int = 20) -> dict:
    tools = tool_specs()
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task_prompt(box.message)},
    ]
    nudged = False
    step = 0
    while step < box.step_limit(max_steps):  # the limit grows once check_inventory knows how many items there are
        step += 1
        compact_openai_messages(messages, box)
        out = await policy.step(messages, tools)
        box.trace.model(name=policy.name, latency_ms=out.latency_ms, input_tokens=out.input_tokens,
                        output_tokens=out.output_tokens, tool_calls=[c.name for c in out.calls], text=out.text)
        messages.append(out.assistant)
        if not out.calls:
            if nudged:
                return {"reason": "model stopped without calling finish", "steps": step}
            nudged = True
            messages.append({"role": "user", "content": "Continue with the tools. Call finish when every item is decided."})
            continue
        for call in out.calls:
            result = await box.call(call.name, call.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result, ensure_ascii=False)})
        if box.finished:
            return {"reason": "finished", "steps": step}
        if box.halted or box.check_budget(step, max_steps):
            return {"reason": f"halted: {box.halted}", "steps": step}
    return {"reason": f"max_steps ({box.step_limit(max_steps)}) reached", "steps": step}
