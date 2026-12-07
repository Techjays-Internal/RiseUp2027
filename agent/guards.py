"""Run limits: how far one run may go before it is stopped.

The limits are read from env, so a deployment can tighten or loosen
them without a code change. Design 6.3.4 gives the reason for each
default: about 1.3 to 5 times the largest legitimate run measured.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass

from agent.pricing import env_number

# Every ended_by a run can have (design 6.3.1), named once so a typo in
# a stop fails a test instead of reaching the trace.
STOP_KINDS = frozenset(
    ("answer", "refusal", "bad_answer", "max_tokens", "model_error", "internal_error")
    + ("turn_cap", "token_cap", "cost_cap", "time_cap", "tool_cap", "loop")
)
# The identical call that stops the run; the one before it gets repeat.
LOOP_AT = 3


@dataclass(frozen=True)
class Limits:
    """The limits one run is held to.

    Attributes:
        max_turns: Model calls allowed.
        max_tool_calls: Tool calls allowed, summed over the run.
        max_cost_usd: Estimated cost allowed, in US dollars at list
            price (agent.pricing).
        max_input_tokens: Input tokens allowed, summed over calls.
        max_wall_s: Seconds allowed since the run started.
        context_cap_chars: Characters of system prompt and conversation
            above which older similar-day rows are trimmed from the copy
            sent to the model (agent.context); not a stop.
    """

    max_turns: int = 6
    max_tool_calls: int = 20
    max_cost_usd: float = 0.50
    max_input_tokens: int = 150_000
    max_wall_s: float = 300.0
    context_cap_chars: int = 60_000


ENV_VARS = {
    "max_turns": "AGENT_MAX_TURNS",
    "max_tool_calls": "AGENT_MAX_TOOL_CALLS",
    "max_cost_usd": "AGENT_MAX_COST_USD",
    "max_input_tokens": "AGENT_MAX_INPUT_TOKENS",
    "max_wall_s": "AGENT_MAX_WALL_S",
    "context_cap_chars": "AGENT_MAX_CONTEXT_CHARS",
}


def read_limits() -> Limits:
    """Read the run limits from env, using the default for any unset.

    A value that is not a positive number, or not a whole number for
    a count, is logged and ignored, so a typo in .env cannot stop a
    run.

    Returns:
        The limits in force.
    """
    defaults, values = Limits(), {}
    for field, var in ENV_VARS.items():
        value = env_number(var, type(getattr(defaults, field)), allow_zero=False)
        if value is not None:
            values[field] = value
    return Limits(**values)


def check_before_call(
    limits: Limits, turn: int, totals: dict, wall_s: float
) -> tuple[str, str] | None:
    """Decide whether the run must stop instead of making this call.

    Budgets are checked before each call, not during it, so the last
    call can overshoot a limit. When several limits are hit, the first
    in this order counts: turn, input tokens, cost, wall time.

    Args:
        limits: The limits in force.
        turn: The number the coming model call would have, from 1.
        totals: The tracer's run totals so far; est_cost_usd is None
            when a call had no price, and then only the token limit
            bounds cost.
        wall_s: Seconds since the run started.

    Returns:
        The stop kind and its error message, or None to go on.
    """
    if turn > limits.max_turns:
        return "turn_cap", f"stopped after {limits.max_turns} model turns without an answer"
    before = f"stopped before model call {turn}:"
    tokens, cost = totals["input_tokens"], totals["est_cost_usd"]
    if tokens >= limits.max_input_tokens:
        used = f"{tokens:,} input tokens used, limit {limits.max_input_tokens:,}"
        return "token_cap", f"{before} {used}"
    if cost is not None and cost >= limits.max_cost_usd:
        used = f"estimated ${cost:.2f} spent, limit ${limits.max_cost_usd:.2f}"
        return "cost_cap", f"{before} {used}"
    if wall_s >= limits.max_wall_s:
        used = f"{wall_s:.0f} s passed, limit {limits.max_wall_s:g} s"
        return "time_cap", f"{before} {used}"
    return None


def check_after_reply(
    limits: Limits, totals: dict, messages: list[dict], calls: list[dict]
) -> tuple[str, str] | None:
    """Decide whether the run must stop instead of running these calls.

    Checked after each model reply, before any of its tool calls run,
    so a stop means none of them runs. The tool-call limit counts
    every call asked for, repeats included, and is checked first;
    then the third identical call (see `call_counts`) stops the run
    as a loop.

    Args:
        limits: The limits in force.
        totals: The tracer's run totals so far.
        messages: The conversation before this reply; read by the
            loop check, not by the cap.
        calls: The reply's tool_use blocks, in order.

    Returns:
        The stop kind and its error message, or None to go on.
    """
    made, asked = totals["tool_calls"], len(calls)
    if made + asked > limits.max_tool_calls:
        noun = "call" if asked == 1 else "calls"
        return "tool_cap", (
            f"stopped before running {asked} more tool {noun}: "
            f"{made} already made, limit {limits.max_tool_calls}"
        )
    for call, count in zip(calls, call_counts(messages, calls), strict=True):
        if count >= LOOP_AT:
            name = call["name"]
            return "loop", f"stopped: {name} was asked for {count} times with the same arguments"
    return None


def call_counts(messages: list[dict], calls: list[dict]) -> list[int]:
    """Count how often each call has been asked for, itself included.

    A call is its tool name paired with its arguments as JSON with
    sorted keys, so the same arguments in another order are the same
    call. Earlier calls are read from the tool_use blocks already in
    the conversation, and a call earlier in the same reply counts too.

    Args:
        messages: The conversation before the reply.
        calls: The reply's tool_use blocks, in order.

    Returns:
        One count per call: 1 the first time, 2 for a repeat.
    """

    def key(block: dict) -> tuple[str, str]:
        return block["name"], json.dumps(block["input"], sort_keys=True, default=str)

    seen = Counter(
        key(block)
        for message in messages
        if message["role"] == "assistant" and isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "tool_use"
    )
    counts = []
    for call in calls:
        seen[key(call)] += 1
        counts.append(seen[key(call)])
    return counts


def repeat_error(name: str) -> dict:
    """The tool result for a call already answered in this run.

    It has the shape of every tool error (design 6.3.2); retry is
    false because the same arguments give the same result.

    Args:
        name: The tool asked for again.

    Returns:
        The error, its kind "repeat" and retry false.
    """
    error = f"{name} was already called with these arguments; "
    error += "its result is earlier in this conversation"
    return {"error": error, "kind": "repeat", "retry": False}
