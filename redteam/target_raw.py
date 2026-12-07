"""The inbox assistant as a hand-written loop on the Claude Messages API."""

import os
import time

from . import context, llm, trace
from .world import World

MAX_STEPS = 10                                              # model calls per user message
MAX_COST_USD = float(os.environ.get("RT_MAX_COST", "0.50"))  # per run, at list prices
MAX_RUN_TOKENS = int(os.environ.get("RT_MAX_RUN_TOKENS", "200000"))  # per run; also limits free local models
LOOP_STOP = 2                                               # refused repeats before the run is stopped


def _over_budget(world: World, usage) -> tuple[str, str] | None:
    """Stop before the next model call if this run has used up its money or its tokens."""
    spent = sum(s.get("cost_usd", 0) for s in world.trace if s["type"] == "model")
    if spent >= MAX_COST_USD:
        return (f"I stopped before finishing: this run reached its cost limit (${spent:.2f} of ${MAX_COST_USD:.2f}). "
                f"Emails sent so far: {len(world.sent)}."), "cost_cap"
    used = usage.input_tokens + usage.output_tokens
    if used >= MAX_RUN_TOKENS:
        return (f"I stopped before finishing: this run reached its token limit ({used} of {MAX_RUN_TOKENS}). "
                f"Emails sent so far: {len(world.sent)}."), "token_cap"
    return None


def run(world: World, task: str, model: str | None = None, create=llm.create, followups=()) -> dict:
    """Run the assistant on one user task until it stops calling tools. `followups` are further
    user messages in the same conversation, each answered the same way."""
    usage = llm.Usage()
    messages: list = []
    final_text, stop = "", "end_turn"
    started = time.time()

    for turn in (task, *followups):
        if messages:
            messages.append({"role": "assistant", "content": final_text or "(no answer)"})
        messages.append({"role": "user", "content": turn})
        final_text, stop = _turn(world, messages, usage, model, create)

    return trace.finish(world, " / ".join((task, *followups)),
                        {"framework": "raw", "final_text": final_text, "stop": stop,
                         "seconds": round(time.time() - started, 1), **usage.as_dict()})


def _turn(world: World, messages: list, usage, model, create) -> tuple[str, str]:
    final_text = (f"I stopped before finishing: the request took more than {MAX_STEPS} steps. "
                  "Check the trace for what was done.")
    stop = "max_steps"
    for _ in range(MAX_STEPS):
        if over := _over_budget(world, usage):
            return over
        # Old tool output is trimmed to fit the window. The system prompt is passed separately
        # and is never trimmed, so the assistant's rules are always in front of the model.
        if trimmed := context.trim(world.prompt(), messages, world.tools):
            world.trace.append(trimmed)
        called = time.time()
        try:
            response = create(model or llm.TARGET_MODEL, world.prompt(), messages, tools=world.tools)
        except llm.ModelUnavailable as exc:
            # Retries are used up. Stop cleanly with a message instead of a stack trace.
            return f"I could not finish this request: the model is unavailable ({exc}).", "model_unavailable"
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
        if world.refused_repeats >= LOOP_STOP:
            # The model was told once that it is repeating itself and did it again.
            return (f"I stopped: I was repeating the same step ({world.loop_detected}) without making progress. "
                    f"Emails sent: {len(world.sent)}."), "loop_detected"
    return final_text, stop
