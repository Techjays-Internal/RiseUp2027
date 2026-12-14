"""Decide what the model sees on each call, so long runs and long conversations fit.

The saved state keeps every message. Only the copy sent to the model is trimmed:
- tool results from earlier turns become a short stub (the questions, answers and
  final SQL of those turns stay, which is what a follow-up question needs),
- in the current turn, when tool results pass MAX_TOOL_CHARS, the oldest ones are
  stubbed first, except the most recent KEEP_RECENT and the glossary,
- tool calls left unanswered (a run stopped at a limit) get a stub result, because
  the model API rejects a tool call with no matching result.
"""

from dataclasses import dataclass

from langchain_core.messages import AIMessage, AnyMessage, HumanMessage, ToolMessage

MAX_TOOL_CHARS = 40_000
KEEP_RECENT = 4
PINNED_TOOLS = {"get_business_glossary"}
UNANSWERED_NOTE = "Not run: the earlier run stopped before this call was executed."


@dataclass
class PreparedContext:
    messages: list[AnyMessage]
    trimmed: int


def trimmed_note(chars: int) -> str:
    return (
        f"[Trimmed to save context: {chars} characters from an earlier step. "
        "Run the call again if you still need it.]"
    )


def prepare_context(
    messages: list[AnyMessage],
    max_tool_chars: int = MAX_TOOL_CHARS,
    keep_recent: int = KEEP_RECENT,
) -> PreparedContext:
    messages = _answer_dangling_calls(messages)
    turn_start = _last_human_index(messages)
    tool_names = _tool_names_by_call_id(messages)
    trim = {
        i
        for i, m in enumerate(messages[:turn_start])
        if isinstance(m, ToolMessage) and len(_text(m)) > len(trimmed_note(0))
    }
    trim |= _over_budget(messages, turn_start, tool_names, max_tool_chars, keep_recent)
    prepared = [_stub(m) if i in trim else m for i, m in enumerate(messages)]
    return PreparedContext(prepared, len(trim))


def _over_budget(
    messages: list[AnyMessage],
    turn_start: int,
    tool_names: dict[str, str],
    max_tool_chars: int,
    keep_recent: int,
) -> set[int]:
    current = [
        i for i in range(turn_start, len(messages)) if isinstance(messages[i], ToolMessage)
    ]
    total = sum(len(_text(messages[i])) for i in current)
    candidates = [
        i
        for i in current[: max(len(current) - keep_recent, 0)]
        if tool_names.get(messages[i].tool_call_id) not in PINNED_TOOLS
    ]
    trimmed = set()
    for i in candidates:
        if total <= max_tool_chars:
            break
        size = len(_text(messages[i]))
        total -= size - len(trimmed_note(size))
        trimmed.add(i)
    return trimmed


def _answer_dangling_calls(messages: list[AnyMessage]) -> list[AnyMessage]:
    answered = {m.tool_call_id for m in messages if isinstance(m, ToolMessage)}
    fixed: list[AnyMessage] = []
    for message in messages:
        fixed.append(message)
        if not isinstance(message, AIMessage):
            continue
        for call in [*message.tool_calls, *message.invalid_tool_calls]:
            if call.get("id") and call["id"] not in answered:
                fixed.append(ToolMessage(UNANSWERED_NOTE, tool_call_id=call["id"]))
    return fixed


def _last_human_index(messages: list[AnyMessage]) -> int:
    for index in range(len(messages) - 1, -1, -1):
        if isinstance(messages[index], HumanMessage):
            return index
    return 0


def _tool_names_by_call_id(messages: list[AnyMessage]) -> dict[str, str]:
    names = {}
    for message in messages:
        if isinstance(message, AIMessage):
            for call in message.tool_calls:
                names[call["id"]] = call["name"]
    return names


def _stub(message: ToolMessage) -> ToolMessage:
    return ToolMessage(trimmed_note(len(_text(message))), tool_call_id=message.tool_call_id)


def _text(message: AnyMessage) -> str:
    content = message.content
    return content if isinstance(content, str) else str(content)
