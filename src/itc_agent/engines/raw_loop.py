"""The agent loop written by hand, with no framework (Week 1, Tuesday).

model call -> tool calls -> tool results -> repeat, until the model answers without tools or the
step cap is hit. Uses the plain OpenAI SDK against any OpenAI-compatible endpoint (SubAPI by default).
"""

from __future__ import annotations

import json
import time

from openai import OpenAI

from ..config import Settings
from ..prompts import SYSTEM_PROMPT
from ..tools import Workspace, openai_tool_schemas, run_tool
from .common import task_prompt


def run_raw(ws: Workspace, tracer, settings: Settings, model: str, max_steps: int) -> tuple[str, str]:
    client = OpenAI(base_url=settings.base_url, api_key=settings.api_key, timeout=settings.timeout_s, max_retries=2)
    tools = openai_tool_schemas(ws)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": task_prompt(ws)},
    ]
    for _ in range(max_steps):
        t0 = time.perf_counter()
        resp = client.chat.completions.create(model=model, messages=messages, tools=tools)
        latency = (time.perf_counter() - t0) * 1000
        choice = resp.choices[0]
        msg = choice.message
        calls = []
        for tc in msg.tool_calls or []:
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = None
            calls.append({"id": tc.id, "name": tc.function.name, "args": args, "raw": tc.function.arguments})
        usage = resp.usage
        tracer.llm_call(latency, usage and usage.prompt_tokens, usage and usage.completion_tokens, calls, msg.content or "", choice.finish_reason)

        # Rebuild the assistant message by hand: the gateway rejects unknown fields.
        assistant: dict = {"role": "assistant", "content": msg.content or ""}
        if calls:
            assistant["tool_calls"] = [
                {"id": c["id"], "type": "function", "function": {"name": c["name"], "arguments": c["raw"] or "{}"}} for c in calls
            ]
        messages.append(assistant)
        if not calls:
            return msg.content or "", "completed"
        for c in calls:
            if c["args"] is None:
                out = json.dumps({"error": f"Arguments for {c['name']} were not valid JSON. Send a JSON object."})
                tracer.tool_call(c["name"], c["raw"], out, 0.0, "invalid_json")
            else:
                out = run_tool(ws, tracer, c["name"], c["args"])
            messages.append({"role": "tool", "tool_call_id": c["id"], "content": out})
    tracer.note("guard", f"max_steps={max_steps} reached; stopping")
    return "", "max_steps"
