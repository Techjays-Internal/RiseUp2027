"""Week 1 Tuesday: the agent loop written by hand, with no framework.

model call -> tool calls -> tool results -> repeat, until the model answers
without calling a tool or the step limit is hit.
"""

import json
import time

from .config import MAX_STEPS, MODEL, make_client
from .prompts import INSTRUCTIONS
from .tools import TOOL_SCHEMAS, RunState, stub_page_result


def run_raw(user_input: str, state: RunState, max_steps: int = MAX_STEPS) -> str:
    client = make_client()
    messages = [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": user_input}]

    page_call_ids: set[str] = set()  # tool_call ids of fetch_store_page, for context trimming

    for _ in range(max_steps):
        state.check_budget()  # week 2: stop before a call that would break the cost cap
        if state.booklet is not None:
            trim_pages(messages, page_call_ids, state)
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
            # subAPI does not validate arguments; RunState.call checks them against the tool's schema.
            try:
                args = json.loads(call.function.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except ValueError as exc:
                result = {"error": f"Invalid tool call: arguments are not valid JSON ({exc}). Call it again "
                                   "with a JSON object of arguments."}
                state.tracer.tool_call(name, {"raw": call.function.arguments}, result, 0, error=str(exc))
            else:
                result = state.call(name, **args)
                if name == "fetch_store_page":
                    page_call_ids.add(call.id)
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result, ensure_ascii=False)})

    return f"Stopped: reached the limit of {max_steps} steps before finishing."


def trim_pages(messages: list[dict], page_call_ids: set[str], state: RunState) -> None:
    """Week 2 context trimming (same policy as the framework agent): after the booklet is created, replace
    fetched page contents with short stubs."""
    trimmed, saved = 0, 0
    for m in messages:
        if m["role"] == "tool" and m["tool_call_id"] in page_call_ids:
            stub = stub_page_result(json.loads(m["content"]))
            if stub:
                new = json.dumps(stub, ensure_ascii=False)
                saved += len(m["content"]) - len(new)
                trimmed += 1
                m["content"] = new
    if trimmed:
        state.tracer.log("context_trimmed", pages=trimmed, chars_saved=saved)
