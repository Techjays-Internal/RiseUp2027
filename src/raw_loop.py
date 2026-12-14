"""Raw agent loop - no framework.

    model call -> tool calls? -> run tools -> append results -> repeat  (until a final answer or max_steps)

Usage:
    python src/raw_loop.py "Where are we wasting money on LLM calls?"
    python src/raw_loop.py "Why is the chatbot so expensive?" --data tmp/case_07/llm_calls.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
from prompts import SYSTEM_PROMPT  # noqa: E402
from run_trace import Trace  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def parse_findings(text: str | None) -> list[dict] | None:
    """Pull the ```json {...}``` block out of the final answer. None if it is missing or malformed."""
    if not text:
        return None
    match = re.search(r"```json\s*(\{.*?\})\s*```", text, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(1)).get("findings")
    except json.JSONDecodeError:
        return None


def run_agent(question: str, model: str | None = None, max_steps: int = 12, verbose: bool = True) -> dict:
    model = model or os.getenv("LLM_MODEL", "claude")
    client = OpenAI(base_url=os.environ["OPENAI_BASE_URL"], api_key=os.environ["OPENAI_API_KEY"],
                    max_retries=0, timeout=180)
    trace = Trace(question, model)
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": question}]
    answer, stop_reason = None, "max_steps"

    for step in range(1, max_steps + 1):
        t0 = time.perf_counter()
        resp = client.chat.completions.create(model=model, messages=messages,
                                              tools=tools.TOOL_SCHEMAS, tool_choice="auto")
        latency = int((time.perf_counter() - t0) * 1000)
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        trace.model_call(step, latency, resp.usage, [c.function.name for c in calls], msg.content)

        if not calls:  # no tool requested -> this is the final answer
            answer, stop_reason = msg.content, "final_answer"
            break

        # The assistant turn (with its tool calls) must go back into the history before the results.
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments}}
                           for c in calls],
        })
        for call in calls:
            t1 = time.perf_counter()
            try:
                args = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                args, result = {}, {"error": "Arguments were not valid JSON."}
            else:
                result = tools.run_tool(call.function.name, args)
            trace.tool_call(step, call.function.name, args, result, int((time.perf_counter() - t1) * 1000))
            if verbose:
                print(f"  step {step}: {call.function.name}({json.dumps(args)})"
                      + (f"  -> ERROR {result['error']}" if "error" in result else ""))
            messages.append({"role": "tool", "tool_call_id": call.id, "content": json.dumps(result)})

    summary = trace.finish(stop_reason, answer)
    summary["findings"] = parse_findings(answer)
    summary["trace_path"] = str(trace.path)
    return summary


def main() -> None:
    ap = argparse.ArgumentParser(description="Run the raw-loop LLM Spend Auditor agent.")
    ap.add_argument("question", nargs="?", default="Where are we wasting money on LLM calls?")
    ap.add_argument("--data", help="path to an llm_calls.jsonl file (default: data/llm_calls.jsonl)")
    ap.add_argument("--model", help="model name sent to the gateway (default: LLM_MODEL from .env)")
    ap.add_argument("--max-steps", type=int, default=12)
    args = ap.parse_args()

    if args.data:
        tools.set_data_path(args.data)
    print(f"Question: {args.question}\n")
    result = run_agent(args.question, args.model, args.max_steps)
    print("\n" + (result["answer"] or f"(no answer - stopped: {result['stop_reason']})"))
    print(f"\n--- {result['stop_reason']} | {result['model_calls']} model calls, {result['tool_calls']} tool calls"
          f" | {result['prompt_tokens']}+{result['completion_tokens']} tokens"
          f" | {result['total_latency_ms'] / 1000:.1f}s | trace: {result['trace_path']}")


if __name__ == "__main__":
    main()
