"""Keep the conversation sent to the model under a size cap (design 6.3.6).

Past the cap, older find_similar_days results lose their per-day rows
and keep their summary. Only the copy sent to the model is trimmed:
the run state keeps the full history, so the step stays pure and both
engines send the same thing.
"""

from __future__ import annotations

import json
import logging

log = logging.getLogger(__name__)

# How many of the most similar dates a trimmed result still lists.
KEEP_DATES = 5
TRIMMED_NOTE = "per-day rows removed to keep the conversation short; summary and top dates kept"


def size(system: str, messages: list[dict]) -> int:
    """Characters sent to the model: the system prompt plus the conversation as JSON.

    Args:
        system: The system prompt.
        messages: The conversation, in the Anthropic message shape.

    Returns:
        The number of characters.
    """
    return len(system) + len(json.dumps(messages, default=str))


def _has_results(message: dict) -> bool:
    """Whether a message holds tool results."""
    return message["role"] == "user" and isinstance(message["content"], list)


def _trimmed(block: dict, names: dict[str, str]) -> dict:
    """The tool_result block, with a similar-day result's rows cut to dates."""
    if block.get("is_error") or names.get(block.get("tool_use_id")) != "find_similar_days":
        return block
    result = json.loads(block["content"])
    rows = result.get("similar_days")
    if not isinstance(rows, list):
        return block
    result["similar_days"] = [{"date": row["date"]} for row in rows[:KEEP_DATES]]
    result["trimmed"] = TRIMMED_NOTE
    return {**block, "content": json.dumps(result)}


def trim(system: str, messages: list[dict], max_chars: int) -> tuple[list[dict], int, int]:
    """The conversation to send, trimmed when it is over the cap.

    Over the cap, every find_similar_days result before the latest
    tool results is trimmed, once, whatever is left after it; the run
    limits bound what remains, and a warning is logged. The latest
    tool results are never trimmed: the model's next step reads them.

    Args:
        system: The system prompt; it counts toward the size.
        messages: The run's conversation; never changed.
        max_chars: The cap, `Limits.context_cap_chars`.

    Returns:
        The messages to send (the same list when under the cap), their
        size in characters, and how many characters were trimmed.
    """
    chars = size(system, messages)
    if chars <= max_chars:
        return messages, chars, 0
    names = {
        block["id"]: block["name"]
        for message in messages
        if message["role"] == "assistant" and isinstance(message["content"], list)
        for block in message["content"]
        if block.get("type") == "tool_use"
    }
    latest = max((i for i, m in enumerate(messages) if _has_results(m)), default=len(messages))
    sent = [
        {**m, "content": [_trimmed(b, names) for b in m["content"]]}
        if i < latest and _has_results(m)
        else m
        for i, m in enumerate(messages)
    ]
    now = size(system, sent)
    level = logging.WARNING if now > max_chars else logging.INFO
    log.log(level, "context %d chars, cap %d: trimmed to %d", chars, max_chars, now)
    return sent, now, chars - now
