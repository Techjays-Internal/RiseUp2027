"""Keep the model's context bounded on long investigations.

Once the history passes ~60% of the context window, old tool results are replaced by short stubs (tool,
arguments, the start of the result and the request IDs it contained). No extra model call: nothing to
hallucinate, nothing to pay for. The request IDs are kept because a report must cite IDs that tools returned;
without them the validator would reject the report.
"""
from __future__ import annotations

import dataclasses
import json
import os
import re

from agent.untrusted import UNTRUSTED_TOOLS, unwrap, wrap_text

DEFAULT_WINDOW_TOKENS = 200_000
THRESHOLD = 0.60
KEEP_RECENT = 4          # the latest tool results are never stubbed
MIN_STUB_CHARS = 800     # smaller results are left alone: a stub would not save anything
HEAD_CHARS = 300
MAX_IDS = 40
_IDS = re.compile(r'"request_id":\s*"([^"]+)"')


def window_tokens() -> int:
    try:
        return int(os.environ.get("SHERLOG_CONTEXT_TOKENS", DEFAULT_WINDOW_TOKENS))
    except ValueError:
        return DEFAULT_WINDOW_TOKENS


def tokens_for(chars: int) -> int:
    return chars // 4 + 1       # rough, but errs the same way every time; real usage is logged separately


def stub(tool: str, arguments, content: str) -> str:
    content = unwrap(content)
    ids = list(dict.fromkeys(_IDS.findall(content)))[:MAX_IDS]
    out = json.dumps({"summarised": True, "tool": tool, "arguments": arguments, "result_start": content[:HEAD_CHARS],
                      "request_ids_seen": ids,
                      "note": "older tool result shortened to save context; call the tool again if you need it"})
    return wrap_text(out) if tool in UNTRUSTED_TOOLS else out   # the kept head is still log text


def _text(content) -> str:
    return content if isinstance(content, str) else json.dumps(content, default=str)


# ---- raw loop (OpenAI-style message dicts) ----------------------------------------------------------------

def compact_raw(messages: list[dict], tool_names: set[str], trace=None, window: int | None = None) -> bool:
    """Shorten old tool results in place. Returns True if anything was changed."""
    window = window or window_tokens()
    before = tokens_for(sum(len(_text(m.get("content"))) + len(json.dumps(m.get("tool_calls", []))) for m in messages))
    if before <= THRESHOLD * window:
        return False
    names = {c["id"]: (c["function"]["name"], c["function"]["arguments"]) for m in messages
             if m["role"] == "assistant" for c in m.get("tool_calls", [])}
    tool_msgs = [m for m in messages if m["role"] == "tool" and names.get(m["tool_call_id"], ("",))[0] in tool_names]
    changed = 0
    for m in tool_msgs[:-KEEP_RECENT]:
        if len(m["content"]) >= MIN_STUB_CHARS and '"summarised": true' not in m["content"]:
            name, args = names[m["tool_call_id"]]
            m["content"] = stub(name, args, m["content"])
            changed += 1
    if changed and trace:
        after = tokens_for(sum(len(_text(m.get("content"))) + len(json.dumps(m.get("tool_calls", []))) for m in messages))
        trace.log("context_compacted", results_shortened=changed, est_tokens_before=before, est_tokens_after=after,
                  window_tokens=window)
    return bool(changed)


# ---- Pydantic AI (ModelMessage objects) --------------------------------------------------------------------

def _pai_size(messages) -> int:
    n = 0
    for msg in messages:
        for p in msg.parts:
            n += len(_text(getattr(p, "content", ""))) + len(_text(getattr(p, "args", "")))
    return n


def make_pai_processor(tool_names: set[str], trace=None, window: int | None = None):
    """A Pydantic AI history processor with the same behaviour as compact_raw."""
    from pydantic_ai.messages import ToolCallPart, ToolReturnPart

    def process(messages):
        w = window or window_tokens()
        before = tokens_for(_pai_size(messages))
        if before <= THRESHOLD * w:
            return messages
        calls = {p.tool_call_id: p.args_as_json_str() for m in messages for p in m.parts if isinstance(p, ToolCallPart)}
        returns = [(i, j) for i, m in enumerate(messages) for j, p in enumerate(m.parts)
                   if isinstance(p, ToolReturnPart) and p.tool_name in tool_names]
        out, changed = list(messages), 0
        for i, j in returns[:-KEEP_RECENT]:
            part = out[i].parts[j]
            text = _text(part.content)
            if len(text) < MIN_STUB_CHARS or '"summarised": true' in text:
                continue
            parts = list(out[i].parts)
            parts[j] = dataclasses.replace(part, content=stub(part.tool_name, calls.get(part.tool_call_id, "{}"), text))
            out[i] = dataclasses.replace(out[i], parts=parts)
            changed += 1
        if changed and trace:
            trace.log("context_compacted", results_shortened=changed, est_tokens_before=before,
                      est_tokens_after=tokens_for(_pai_size(out)), window_tokens=w)
        return out

    return process
