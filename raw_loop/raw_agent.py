"""
Tuesday exercise: the agent loop written by hand. No LangChain, no LangGraph.

    python raw_loop/raw_agent.py "How many days of milk do we have left?"

The whole "agent" is the while-loop in run(): call the model; if it asks for
tools, run them and append the results; repeat until it answers in plain text
or MAX_STEPS is reached. Compare with shop_agent/agent.py, where LangGraph
does all of this.
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # so imports work from any folder

from dotenv import load_dotenv
from openai import OpenAI

from shop_agent.tools import get_sales, get_stock   # plain Python functions
from shop_agent.tracing import TraceWriter          # plain JSONL writer

load_dotenv()
MAX_STEPS = 8
MODEL = os.getenv("MODEL", "openai:claude").split(":", 1)[-1]  # "openai:claude" -> "claude"

SYSTEM = ("You help a supermarket manager. Use the tools to look up stock and sales "
          "before answering. Never invent numbers. Keep the answer short.")

# Tool schemas written by hand. They must be kept in sync with the functions
# manually: this is one of the tedious parts a framework removes.
TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "get_stock",
        "description": "Current stock for one item, or all items if item is omitted. "
                       "Returns qty, unit, reorder_level and days_of_stock_left.",
        "parameters": {"type": "object", "properties": {
            "item": {"type": "string", "description": "Product name, e.g. Milk"}}},
    }},
    {"type": "function", "function": {
        "name": "get_sales",
        "description": "Daily sales for one item over the last N days, with the "
                       "average per day on normal days and on promo days.",
        "parameters": {"type": "object", "required": ["item"], "properties": {
            "item": {"type": "string"},
            "days": {"type": "integer", "description": "1-35, default 28"}}},
    }},
]
TOOL_FUNCTIONS = {"get_stock": get_stock, "get_sales": get_sales}


def run(question: str) -> str:
    client = OpenAI(max_retries=1, timeout=180)  # reads OPENAI_API_KEY / OPENAI_BASE_URL
    trace = TraceWriter(question, MODEL)
    # The conversation history is ours to manage: every reply and every tool
    # result must be appended by hand, in the format the API expects.
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]

    for step in range(1, MAX_STEPS + 1):
        started = time.perf_counter()
        response = client.chat.completions.create(model=MODEL, messages=messages, tools=TOOL_SCHEMAS)
        latency_ms = int((time.perf_counter() - started) * 1000)
        reply = response.choices[0].message
        usage = response.usage
        calls = reply.tool_calls or []
        print(f"[step {step}] model: {usage.prompt_tokens} in / {usage.completion_tokens} out, "
              f"{latency_ms} ms -> {[c.function.name for c in calls] or 'final answer'}")
        trace.model_call(usage.prompt_tokens, usage.completion_tokens, latency_ms,
                         [{"tool": c.function.name, "args": c.function.arguments} for c in calls])

        if not calls:  # stop condition 1: a plain-text answer
            trace.run_end(reply.content or "")
            print(f"trace: {trace.path}")
            return reply.content or ""

        messages.append({"role": "assistant", "content": reply.content, "tool_calls": [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in calls]})

        for call in calls:
            started = time.perf_counter()
            try:  # the model can send a wrong name or broken JSON: handle both
                args = json.loads(call.function.arguments or "{}")
                result = TOOL_FUNCTIONS[call.function.name](**args)
            except Exception as exc:
                args, result = {}, {"error": f"{type(exc).__name__}: {exc}"}
            text = json.dumps(result)
            tool_ms = int((time.perf_counter() - started) * 1000)
            print(f"         tool: {call.function.name}({args}) -> {text[:100]}")
            trace.tool_call(call.function.name, args, text, tool_ms)
            # Each result must carry the id of the call it answers.
            messages.append({"role": "tool", "tool_call_id": call.id, "content": text})

    # stop condition 2: the step limit, so the loop can never run forever
    answer = f"Stopped: reached MAX_STEPS ({MAX_STEPS}) without a final answer."
    trace.run_end(answer, status="step_limit")
    print(f"trace: {trace.path}")
    return answer


if __name__ == "__main__":
    print("\n" + run(" ".join(sys.argv[1:]) or "How many days of milk do we have left?"))
