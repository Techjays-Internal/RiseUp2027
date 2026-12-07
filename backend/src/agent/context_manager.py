"""Per-run context budget for the LangGraph agent (Week 2 Day 4).

Before every model call, `ContextManager.prepare(messages)` returns the messages to send:

1. Estimate the prompt size. There is no Claude tokenizer available offline (subAPI does not expose
   one and adding one would be a dependency), so the size is an *estimate*:
       ceil(characters / CONTEXT_CHARS_PER_TOKEN) + a fixed overhead per message and per tool call,
   plus the tool definitions (they are sent with every request). The default 1.5 chars/token is
   conservative: on the Day 3 golden traces, tool-result JSON measured ~1.5-2.5 chars per reported
   token, and English prose is usually higher. Estimates are labelled as estimates, never as counts.
2. Within budget: the messages are sent unchanged.
3. Over budget: older tool results (from turns before the latest one) are *compacted*, oldest first,
   until the estimate fits. Compacting keeps every scalar field verbatim (NAVs, prices, dates,
   returns, codes, names), shortens only lists (first CONTEXT_KEEP_LIST_ITEMS items, plus a count of
   what was omitted) and very long text, and marks the result `"compacted": true`. Messages are never
   removed, so every assistant tool call keeps its tool result (pairing is preserved).
4. Never compacted: the system prompt, the user's request, assistant messages, and the tool results of
   the latest tool-call turn (the evidence the model is about to use).
5. If the protected messages alone are over budget, or compaction cannot bring the estimate under
   it, `ContextLimitExceeded` is raised and the graph stops with status "context_limit_exceeded"
   rather than answering from partial data.

The full, uncompacted history stays in LangGraph state and in the trace; only the request is shortened.
One ContextManager per run, so nothing is shared between runs.
"""

import json
import math

MESSAGE_OVERHEAD_TOKENS = 6
TOOL_CALL_OVERHEAD_TOKENS = 10
KEEP_LIST_ITEMS = 5
MAX_TEXT_CHARS = 300
COMPACTION_NOTE = ("Older tool result shortened to fit the context budget: all single values are kept exactly; "
                   "only long lists were cut (see *_omitted).")


class ContextLimitExceeded(Exception):
    def __init__(self, estimated_tokens: int, budget_tokens: int, protected_tokens: int,
                 compacted: list[str] | None = None):
        super().__init__(f"estimated context {estimated_tokens} tokens exceeds the budget of {budget_tokens} "
                         f"(protected messages alone: {protected_tokens})")
        self.estimated_tokens = estimated_tokens
        self.budget_tokens = budget_tokens
        self.protected_tokens = protected_tokens
        self.compacted = compacted or []  # tool results compacted before giving up (compaction was tried)


def _compact_value(value, depth: int = 0):
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if isinstance(item, list) and len(item) > KEEP_LIST_ITEMS:
                out[key] = [_compact_value(x, depth + 1) for x in item[:KEEP_LIST_ITEMS]]
                out[f"{key}_omitted"] = len(item) - KEEP_LIST_ITEMS
            else:
                out[key] = _compact_value(item, depth + 1)
        return out
    if isinstance(value, list):
        return [_compact_value(x, depth + 1) for x in value]
    if isinstance(value, str) and len(value) > MAX_TEXT_CHARS:
        return value[:MAX_TEXT_CHARS] + "...(shortened)"
    return value  # numbers, numeric strings, dates, booleans, None: unchanged


def compact_tool_content(content: str) -> str:
    """Return a shorter tool-message content that keeps every scalar value exactly."""
    try:
        result = json.loads(content)
    except (TypeError, ValueError):
        return content if len(content) <= MAX_TEXT_CHARS else content[:MAX_TEXT_CHARS] + "...(shortened)"
    if not isinstance(result, dict):
        return content
    compacted = _compact_value(result)
    compacted["compacted"] = True
    compacted["compaction_note"] = COMPACTION_NOTE
    text = json.dumps(compacted, ensure_ascii=False)
    return text if len(text) < len(content) else content


class ContextManager:
    def __init__(self, max_tokens: int, chars_per_token: float = 1.5, tool_definitions: list | None = None):
        if max_tokens <= 0 or chars_per_token <= 0:
            raise ValueError("max_tokens and chars_per_token must be positive")
        self.max_tokens = max_tokens
        self.chars_per_token = chars_per_token
        self.tools_tokens = self._chars(json.dumps(tool_definitions or [], ensure_ascii=False))
        self._compacted: dict[str, str] = {}  # tool_call_id -> compacted content (stable across turns)
        self.peak_estimated_tokens = 0
        self.last_estimated_tokens = 0
        self.trim_events = 0
        self.limit_exceeded = False

    # ----- estimation -----

    def _chars(self, text: str) -> int:
        return math.ceil(len(text) / self.chars_per_token)

    def message_tokens(self, message: dict) -> int:
        content = message.get("content") or ""
        tokens = MESSAGE_OVERHEAD_TOKENS + self._chars(content if isinstance(content, str) else json.dumps(content))
        for tc in message.get("tool_calls") or []:
            function = tc.get("function", {})
            tokens += TOOL_CALL_OVERHEAD_TOKENS + self._chars(f"{function.get('name', '')}{function.get('arguments', '')}")
        return tokens

    def estimate(self, messages: list[dict]) -> int:
        return self.tools_tokens + sum(self.message_tokens(m) for m in messages)

    # ----- trimming -----

    @staticmethod
    def active_start(messages: list[dict]) -> int:
        """Index of the latest assistant tool-call message if only its tool results follow it, else len()."""
        for index in range(len(messages) - 1, -1, -1):
            message = messages[index]
            if message.get("role") == "assistant" and message.get("tool_calls"):
                if all(m.get("role") == "tool" for m in messages[index + 1:]):
                    return index
                break
            if message.get("role") != "tool":
                break
        return len(messages)

    def prepare(self, messages: list[dict]) -> tuple[list[dict], dict | None]:
        """Return (messages to send, trim info or None). Raises ContextLimitExceeded if it cannot fit safely."""
        prepared = [dict(m, content=self._compacted[m["tool_call_id"]])
                    if m.get("role") == "tool" and m.get("tool_call_id") in self._compacted else m
                    for m in messages]
        before = self.estimate(messages)
        estimate = self.estimate(prepared)
        newly_compacted = []
        if estimate > self.max_tokens:
            active = self.active_start(prepared)
            for index, message in enumerate(prepared[:active]):
                if estimate <= self.max_tokens:
                    break
                call_id = message.get("tool_call_id")
                if message.get("role") != "tool" or not call_id or call_id in self._compacted:
                    continue
                shorter = compact_tool_content(message.get("content") or "")
                if shorter == message.get("content"):
                    continue
                self._compacted[call_id] = shorter
                estimate -= self.message_tokens(message)
                prepared[index] = dict(message, content=shorter)
                estimate += self.message_tokens(prepared[index])
                newly_compacted.append(call_id)
        self.peak_estimated_tokens = max(self.peak_estimated_tokens, before)
        self.last_estimated_tokens = estimate
        if estimate > self.max_tokens:
            self.limit_exceeded = True
            active = self.active_start(prepared)
            protected = self.tools_tokens + sum(
                self.message_tokens(m) for i, m in enumerate(prepared)
                if i >= active or m.get("role") in ("system", "user") or m.get("role") == "assistant")
            raise ContextLimitExceeded(estimate, self.max_tokens, protected, newly_compacted)
        info = None
        if newly_compacted:
            self.trim_events += 1
            info = {"estimated_tokens_before": before, "estimated_tokens_after": estimate,
                    "budget_tokens": self.max_tokens, "compacted_tool_call_ids": newly_compacted}
        return prepared, info

    def summary(self) -> dict:
        return {
            "budget_tokens": self.max_tokens,
            "estimate_method": f"approximation: ceil(chars / {self.chars_per_token:g}) + per-message overhead; "
                               "not an exact token count",
            "peak_estimated_tokens": self.peak_estimated_tokens,
            "last_estimated_tokens": self.last_estimated_tokens,
            "trim_events": self.trim_events,
            "compacted_tool_results": len(self._compacted),
            "limit_exceeded": self.limit_exceeded,
        }
