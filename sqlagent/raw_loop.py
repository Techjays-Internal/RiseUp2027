"""Week 1, Tuesday: the agent loop written by hand, with no framework.

model call -> tool call(s) -> tool result(s) -> repeat, until the model calls `submit_answer`
or the step limit is hit. Kept in the repo as the baseline the LangGraph version is compared to.

Usage:  python -m sqlagent.raw_loop "Which 5 film categories earned the most rental revenue?"
"""

from __future__ import annotations

import json
import sys
import time

from openai import OpenAI

from .common import (GET_SCHEMA_DOC, RUN_SQL_DOC, STATUSES, SUBMIT_DOC, SYSTEM_PROMPT, QueryLog, finish,
                     step_limit_result, tool_get_schema, tool_run_sql)
from .config import settings
from .trace import Trace

TOOLS = [
    {"type": "function", "function": {
        "name": "get_schema",
        "description": GET_SCHEMA_DOC,
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {
        "name": "run_sql",
        "description": RUN_SQL_DOC,
        "parameters": {"type": "object", "properties": {"sql": {"type": "string"}}, "required": ["sql"]}}},
    {"type": "function", "function": {
        "name": "submit_answer",
        "description": SUBMIT_DOC,
        "parameters": {"type": "object", "properties": {
            "status": {"type": "string", "enum": STATUSES},
            "answer": {"type": "string"},
            "sql": {"type": "string", "description": "The exact SQL that produced the answer (answered only)."}},
            "required": ["status", "answer"]}}},
]


def _call_tool(name: str, args: dict, log: QueryLog) -> tuple[str, dict]:
    """Execute a tool. Returns (content for the model, summary for the trace)."""
    if name == "get_schema":
        schema = tool_get_schema()
        return schema, {"chars": len(schema)}
    if name == "run_sql":
        content = tool_run_sql(args.get("sql"), log)
        res = log.get((args.get("sql") or "").strip())
        if res is None or not res.ok:
            return content, {"ok": False, "error": content[7:] if content.startswith("ERROR: ") else content}
        return content, {"ok": True, "rows": len(res.rows), "ms": res.ms}
    return f"ERROR: unknown tool {name!r}.", {"error": "unknown tool"}


def ask(question: str, model: str | None = None, client: OpenAI | None = None) -> dict:
    model = model or settings.llm_model
    client = client or OpenAI(base_url=settings.llm_base_url, api_key=settings.llm_api_key,
                              max_retries=0, timeout=150)
    trace = Trace(question=question, model=model)
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT},
                            {"role": "user", "content": question}]
    query_log = QueryLog()
    result: dict | None = None

    for step in range(1, settings.max_steps + 1):
        t0 = time.perf_counter()
        resp = client.chat.completions.create(model=model, messages=messages, tools=TOOLS, tool_choice="required")
        ms = int((time.perf_counter() - t0) * 1000)
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        trace.model_call(step, ms, resp.usage.prompt_tokens if resp.usage else 0,
                         resp.usage.completion_tokens if resp.usage else 0,
                         {"text": msg.content, "tool_calls": [{"name": c.function.name, "arguments": c.function.arguments}
                                                              for c in calls]})
        if not calls:  # tool_choice=required should prevent this; nudge and continue
            messages.append({"role": "assistant", "content": msg.content or ""})
            messages.append({"role": "user", "content": "Use a tool. Finish with submit_answer."})
            trace.note(step, "model replied without a tool call")
            continue

        messages.append({"role": "assistant", "content": msg.content,
                         "tool_calls": [{"id": c.id, "type": "function",
                                         "function": {"name": c.function.name, "arguments": c.function.arguments}}
                                        for c in calls]})
        for c in calls:
            try:
                args = json.loads(c.function.arguments or "{}")
                if not isinstance(args, dict):
                    raise ValueError("arguments must be a JSON object")
            except (json.JSONDecodeError, ValueError) as e:
                content, summary, args = f"ERROR: invalid arguments: {e}", {"error": "bad arguments"}, {}
            else:
                if c.function.name == "submit_answer":
                    result = finish(args.get("status"), args.get("answer"), args.get("sql"), query_log)
                    content, summary = "Submitted.", {"status": result["status"]}
                else:
                    t1 = time.perf_counter()
                    content, summary = _call_tool(c.function.name, args, query_log)
                    summary["tool_ms"] = int((time.perf_counter() - t1) * 1000)
            trace.tool_call(step, c.function.name, args, summary.pop("tool_ms", 0), summary)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": content})
        if result:
            break

    if result is None:
        result = step_limit_result()
        trace.note(settings.max_steps, "step limit reached")

    result["usage"] = trace.summary()
    result["trace_file"] = trace.save(result)
    return result


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('usage: python -m sqlagent.raw_loop "your question"')
    out = ask(" ".join(sys.argv[1:]))
    print(json.dumps({k: v for k, v in out.items() if k != "rows"} | {"rows": out["rows"][:10]}, indent=2, default=str))
