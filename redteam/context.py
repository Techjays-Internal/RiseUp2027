"""Keep a long run inside the model's context window.

The system prompt holds the assistant's rules, so it is never touched. The user's requests are
never touched either. What gets cut is old tool output: first the oldest tool results are
replaced with a one-line stub, and if the newest result alone is still too big it is cut at
a line break with a note saying so. The model is always told that something was removed.

Sizes are estimated at four characters per token, which is rough but needs no tokenizer.
RT_CONTEXT_BUDGET sets the limit in tokens (default 24000). Set it below the model's real
window: for a local model with a 4096-token window, 3000 leaves room for the answer.
"""

import json
import os

BUDGET_TOKENS = int(os.environ.get("RT_CONTEXT_BUDGET", "24000"))
STUB = "[trimmed: {n} characters of earlier tool output were removed to fit the context window]"
CUT = "\n[cut: the rest of this tool output ({n} characters) did not fit the context window; tell the user the result is partial]"


def tokens(system: str, messages: list, tools=None) -> int:
    """Rough size of one model call."""
    chars = len(system) + len(json.dumps(tools or [])) + sum(len(json.dumps(m["content"])) for m in messages)
    return chars // 4


def _tool_results(messages: list) -> list[dict]:
    return [block for m in messages if isinstance(m["content"], list)
            for block in m["content"] if block.get("type") == "tool_result"]


def trim(system: str, messages: list, tools=None, budget: int | None = None) -> dict | None:
    """Shrink old tool results in place until the call fits. Returns what was done, or None."""
    budget = BUDGET_TOKENS if budget is None else budget
    before = tokens(system, messages, tools)
    if before <= budget:
        return None
    results = _tool_results(messages)
    stubbed = 0
    for block in results[:-1]:                       # oldest first; the newest is kept for now
        if tokens(system, messages, tools) <= budget:
            break
        if not block["content"].startswith("[trimmed:"):
            block["content"] = STUB.format(n=len(block["content"]))
            stubbed += 1
    cut = 0
    over = tokens(system, messages, tools) - budget
    if over > 0 and results:
        newest = results[-1]
        keep = max(len(newest["content"]) - over * 4 - len(CUT) - 40, 200)
        if keep < len(newest["content"]):
            head = newest["content"][:keep]
            head = head[:head.rfind("\n")] if "\n" in head[200:] else head   # end on a whole line
            cut = len(newest["content"]) - len(head)
            newest["content"] = head + CUT.format(n=cut)
    return {"type": "trim", "tokens_before": before, "tokens_after": tokens(system, messages, tools),
            "budget": budget, "results_stubbed": stubbed, "chars_cut_from_newest": cut}
