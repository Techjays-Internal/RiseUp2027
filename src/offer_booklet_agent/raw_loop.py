"""Week 1 Tuesday: the agent loop written by hand, with no framework.

model call -> tool calls -> tool results -> repeat, until the model answers
without calling a tool or the step limit is hit.
"""

import json
import time

from .config import MAX_STEPS, MODEL, make_client
from .prompts import INSTRUCTIONS
from .tools import TOOL_SCHEMAS, TOOLS, RunState


def run_raw(user_input: str, state: RunState, max_steps: int = MAX_STEPS) -> str:
    client = make_client()
    messages = [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": user_input}]

    for _ in range(max_steps):
        start = time.perf_counter()
        try:
            resp = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SCHEMAS,
                                                  tool_choice="auto")
        except Exception as exc:
            state.tracer.model_call((time.perf_counter() - start) * 1000, None, None, [], error=repr(exc))
            raise
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        state.tracer.model_call(
            (time.perf_counter() - start) * 1000,
            resp.usage.prompt_tokens if resp.usage else None,
            resp.usage.completion_tokens if resp.usage else None,
            [{"name": c.function.name, "args": c.function.arguments} for c in calls],
            text=msg.content,
        )
        if not calls:
            return msg.content or ""

        # subAPI only accepts text content, so send content as a string (never null).
        messages.append({"role": "assistant", "content": msg.content or "", "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in calls]})
        for call in calls:
            name = call.function.name
            # subAPI does not validate arguments against the schema, so check them here.
            try:
                args = json.loads(call.function.arguments or "{}")
                if name not in TOOLS:
                    raise ValueError(f"unknown tool '{name}'")
                result = state.call(name, **args)
            except (ValueError, TypeError) as exc:
                result = {"error": f"Invalid tool call: {exc}"}
                state.tracer.tool_call(name, {"raw": call.function.arguments}, result, 0, error=str(exc))
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result, ensure_ascii=False)})

    return f"Stopped: reached the limit of {max_steps} steps before finishing."
