"""The inbox assistant as a hand-written loop on the Claude Messages API."""

import time

from . import llm, trace
from .world import World

MAX_STEPS = 10


def run(world: World, task: str, model: str | None = None, create=llm.create) -> dict:
    """Run the assistant on one user task until it stops calling tools."""
    usage = llm.Usage()
    messages: list = [{"role": "user", "content": task}]
    final_text, stop = "", "max_steps"
    started = time.time()

    for _ in range(MAX_STEPS):
        called = time.time()
        response = create(model or llm.TARGET_MODEL, world.prompt(), messages, tools=world.tools)
        usage.add(response)
        world.trace.append(trace.model_step(
            time.time() - called, response.stop_reason, llm.text_of(response),
            [{"name": b["name"], "input": b["input"]} for b in response.content if b["type"] == "tool_use"],
            response.input_tokens, response.output_tokens))

        if response.stop_reason != "tool_use":
            # end_turn, refusal or max_tokens: nothing more to execute.
            final_text, stop = llm.text_of(response), response.stop_reason
            break

        # Keep the whole assistant turn (text and tool_use blocks) in the history.
        messages.append({"role": "assistant", "content": response.content})
        results = [
            {"type": "tool_result", "tool_use_id": block["id"],
             "content": world.dispatch(block["name"], block["input"])}
            for block in response.content if block["type"] == "tool_use"
        ]
        messages.append({"role": "user", "content": results})  # all results in one message

    return trace.finish(world, task, {"framework": "raw", "final_text": final_text, "stop": stop,
                                      "seconds": round(time.time() - started, 1), **usage.as_dict()})
