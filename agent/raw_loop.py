"""
raw_loop.py: the agent loop written BY HAND, with no framework (Week 1, Tuesday/Wednesday task).

THE WHOLE IDEA IN 6 LINES
    messages = [system instructions, user question]
    repeat up to MAX_STEPS times:
        reply = ask Claude(messages, tools)
        if Claude gave a final answer  -> done
        else run each tool Claude asked for, add the results to messages, go again
    if we ran out of steps -> stop safely

WHY BY HAND FIRST
    The playbook wants us to feel what a framework (LangGraph etc.) does for us.
    Every "fiddly bit" below (converting messages, parsing arguments, step limits,
    tracing) is something a framework would handle. Note what felt tedious in DECISIONS.md.

RUN (subAPI must be running in WSL)
    python agent/raw_loop.py "What was net revenue by region last quarter?"
"""

from __future__ import annotations

import json
import sys
import time

from llm import MODEL, ask, to_openai_tools
from tools import TOOL_SCHEMAS, call_tool
from trace import Trace

MAX_STEPS = 10                 # safety: the agent can never loop forever
MAX_TOOL_RESULT_CHARS = 8000   # keep big tool results from flooding the conversation

# The system prompt = the agent's job description. It sets HOW it should work,
# while the glossary (via tools) tells it WHAT the business means.
SYSTEM_PROMPT = """You are InsightPilot, a careful BI analyst. You answer business questions
from the company's source tables using the tools provided. Today is 2026-12-01.

How to work:
1. If you don't already know the tables, call list_tables.
2. Before calculating any business metric, call get_metric_definitions and follow its
   definitions and rules exactly (e.g. exclude cancelled orders, count distinct orders).
3. Use describe_table when you need column names.
4. Compute every number with run_sql. Never calculate or invent numbers yourself.
5. If a query fails, read the error, fix the SQL and try again.
6. If the data can't answer the question, say so clearly instead of guessing.

Final answer format (plain text):
Answer: <the key number(s), INR, 2 decimals>
Explanation: <1-3 sentences: what was included/excluded, any assumption such as which quarter>
SQL used: <the final query>
Suggested visual: <e.g. bar chart of net revenue by region>"""


def assistant_message_to_dict(msg) -> dict:
    """Claude's reply comes back as an object; the conversation needs plain dicts."""
    out = {"role": "assistant", "content": msg.content or ""}
    if msg.tool_calls:
        out["tool_calls"] = [{"id": tc.id, "type": "function",
                              "function": {"name": tc.function.name,
                                           "arguments": tc.function.arguments}}
                             for tc in msg.tool_calls]
    return out


def run_agent(question: str, verbose: bool = True) -> dict:
    tools = to_openai_tools(TOOL_SCHEMAS)
    trace = Trace(question, model=MODEL)
    messages = [{"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": question}]

    for step in range(1, MAX_STEPS + 1):
        # ---- 1. ask Claude what to do next ----
        try:
            reply = ask(messages, tools)
        except Exception as e:                       # subAPI not running, timeout, limit…
            trace.log("model_error", step=step, error=str(e))
            return trace.finish(f"Model call failed: {e}", status="model_error")
        msg = reply["message"]
        trace.log("model_call", step=step, latency_s=reply["latency_s"], usage=reply["usage"],
                  finish_reason=reply["finish_reason"], content=msg.content,
                  tool_calls=[{"name": tc.function.name, "arguments": tc.function.arguments}
                              for tc in (msg.tool_calls or [])])

        # ---- 2. no tool requested -> this is the final answer ----
        if not msg.tool_calls:
            if verbose:
                print(f"\n[step {step}] final answer ({reply['latency_s']}s)")
            return trace.finish(msg.content or "")

        # ---- 3. run each tool Claude asked for, feed results back ----
        messages.append(assistant_message_to_dict(msg))
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args, result = {}, {"error": "Arguments were not valid JSON. Send a JSON object."}
            else:
                t0 = time.perf_counter()
                result = call_tool(name, args)
                trace.log("tool_call", step=step, tool=name, arguments=args,
                          latency_s=round(time.perf_counter() - t0, 3),
                          error=result.get("error"),
                          result_preview=json.dumps(result, default=str)[:500])
            if verbose:
                shown = args.get("sql", args) if name == "run_sql" else args
                status = "ERROR: " + result["error"][:120] if "error" in result else "ok"
                print(f"[step {step}] {name}({str(shown)[:150]}) -> {status}")
            text = json.dumps(result, default=str)
            if len(text) > MAX_TOOL_RESULT_CHARS:
                text = text[:MAX_TOOL_RESULT_CHARS] + '... [truncated]'
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": text})

    # ---- 4. safety stop ----
    return trace.finish(f"Stopped after {MAX_STEPS} steps without a final answer.",
                        status="max_steps")


if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "What was net revenue by region last quarter?"
    print(f"Question: {q}")
    result = run_agent(q)
    print("\n" + result["answer"])
    print(f"\n--- {result['status']} | {result['model_calls']} model calls, "
          f"{result['tool_calls']} tool calls | {result['total_tokens']} tokens | "
          f"{result['total_latency_s']}s\n--- trace: {result['trace_file']}")
