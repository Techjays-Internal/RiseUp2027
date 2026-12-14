"""Context compaction: shrink old tool results and drop the oldest turns before a model call.

Only the copy sent to the model is compacted; the checkpointed history is untouched.
"""

from langchain.agents.middleware import wrap_model_call
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage

from support_resolver.trace.tracer import Tracer

STUB_CHARS = 120


def stub(tool_name: str | None, content: object) -> str:
    return f"{tool_name or 'tool'}: {str(content)[:STUB_CHARS]} [compacted]"


def _chars(messages: list[BaseMessage]) -> int:
    return sum(len(str(m.content)) for m in messages)


def _turns(messages: list[BaseMessage]) -> list[list[BaseMessage]]:
    """Split at each HumanMessage; messages before the first one form their own leading group."""
    turns: list[list[BaseMessage]] = []
    for m in messages:
        if isinstance(m, HumanMessage) or not turns:
            turns.append([])
        turns[-1].append(m)
    return turns


def compact_messages(messages: list[BaseMessage], *, keep_turns: int = 2,
                     max_chars: int = 40_000) -> list[BaseMessage]:
    """Stub old tool results (structure kept so tool-call ids pair up), then drop the oldest turns
    while over max_chars. The latest turn is never dropped. The input is not mutated."""
    turns = _turns(messages)
    call_names = {c["id"]: c["name"] for m in messages if isinstance(m, AIMessage) for c in m.tool_calls}
    old = max(len(turns) - keep_turns, 0)
    out_turns = []
    for i, turn in enumerate(turns):
        if i >= old:
            out_turns.append(list(turn))
            continue
        out_turns.append([
            m.model_copy(update={"content": stub(m.name or call_names.get(m.tool_call_id), m.content)})
            if isinstance(m, ToolMessage) else m
            for m in turn
        ])
    while len(out_turns) > 1 and _chars([m for t in out_turns for m in t]) > max_chars:
        out_turns.pop(0)
    out = [m for t in out_turns for m in t]
    while out and isinstance(out[0], ToolMessage):  # never start on an orphaned tool result
        out.pop(0)
    return out


def compaction_middleware(tracer: Tracer, keep_turns: int = 2, max_chars: int = 40_000):
    """wrap_model_call middleware that sends the model a compacted copy of request.messages."""

    @wrap_model_call
    def compaction(request, handler):
        before = _chars(request.messages)
        compacted = compact_messages(request.messages, keep_turns=keep_turns, max_chars=max_chars)
        after = _chars(compacted)
        if after != before or len(compacted) != len(request.messages):
            tracer.event("context_compacted", before_chars=before, after_chars=after)
            request = request.override(messages=compacted)
        return handler(request)

    return compaction
