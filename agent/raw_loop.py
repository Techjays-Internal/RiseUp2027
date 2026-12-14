"""InboxGuard - raw agent loop, no framework (kept for comparison with graph.py).

The loop: model call -> tool calls -> tool results -> repeat until a final answer
or MAX_STEPS model calls.

Usage:
    python -m agent.raw_loop "VM-SBIKYC" "Your KYC expires today, update at bit.ly/x"
"""

import json
import sys

from agent.core import (MAX_MESSAGE_CHARS, MAX_STEPS, SYSTEM, Trace, execute_tools, fallback, first_prompt,
                        parse_reply, precheck_links)
from agent.llm import LLMError, complete


def run(sender: str, text: str, run_id: str | None = None) -> dict:
    trace = Trace("raw", sender, text)
    if len(text) > MAX_MESSAGE_CHARS:
        trace.add("harness", event="message_truncated", detail=f"{len(text)} chars; every link checked")
        precheck_links(text, trace)
    transcript = [first_prompt(sender, text)]
    for _ in range(MAX_STEPS):
        try:
            reply, meta = complete(SYSTEM, "\n\n".join(transcript))
        except LLMError as exc:  # retries exhausted: stop cleanly instead of crashing
            trace.add("harness", event="model_unavailable", detail=str(exc)[:200])
            return trace.finish(fallback("Could not finish the check: the AI model was unavailable.",
                                         "model_unavailable"), run_id)
        out, error = parse_reply(reply)
        trace.add("model_call", reply=reply, **meta)
        if error:
            transcript.append(error)
            continue
        if "final" in out:
            return trace.finish(out["final"], run_id)
        transcript.append(reply)
        transcript.append(execute_tools(out["tool_calls"], trace))
    trace.add("harness", event="step_limit", detail=f"stopped after {MAX_STEPS} model calls")
    return trace.finish(fallback(f"Stopped after {MAX_STEPS} AI steps without a decision.", "max_steps"), run_id)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit('usage: python -m agent.raw_loop "<sender>" "<message text>"')
    result = run(sys.argv[1], sys.argv[2])
    print(json.dumps(result["final"], indent=2, ensure_ascii=False))
    print(f"\ntotals: {result['totals']}\ntrace:  {result['trace_file']}")
