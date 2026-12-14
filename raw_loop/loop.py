"""The hand-written agent loop (no framework): model call -> tool calls -> tool results -> repeat.

Kept deliberately small so DECISIONS.md can compare it honestly with the framework version."""
from __future__ import annotations

import time

from openai import OpenAI

from agent.config import Settings
from agent.harness import budget_message, completion_issue, over_budget, retrier_for, shorten_old_tool_messages
from agent.tools import TOOL_SCHEMAS
from agent.trace import Tracer


def make_client(settings: Settings) -> OpenAI:
    return OpenAI(base_url=settings.base_url, api_key=settings.api_key, max_retries=0, timeout=150)


def run_raw(system: str, user: str, toolbox, tracer: Tracer, settings: Settings, client=None) -> str:
    client = client or make_client(settings)
    retrier = retrier_for(settings, tracer)
    messages: list[dict] = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    nudged = False
    for _ in range(settings.max_steps):
        t0 = time.monotonic()
        try:
            resp = retrier.call(client.chat.completions.create, model=settings.model,
                                messages=shorten_old_tool_messages(messages),
                                tools=getattr(toolbox, "schemas", TOOL_SCHEMAS), tool_choice="auto")
        except Exception as e:  # transient errors were already retried with backoff; never lose the trace
            tracer.error_step("model", str(e), time.monotonic() - t0)
            tracer.finish("error")
            return f"ERROR: model call failed ({type(e).__name__}: {e}). Changes applied so far are in the log."
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        tracer.model_step(settings.model, len(messages), resp, time.monotonic() - t0,
                          output=msg.content if not calls else [c.function.name for c in calls])
        if not calls:
            issue = None if nudged else completion_issue(toolbox, msg.content or "")
            if issue:  # completion check (Week 3): one reminder, e.g. a proposal never sent to the developer gate
                nudged = True
                tracer.guard_step("completion_check", issue)
                messages += [{"role": "assistant", "content": msg.content or ""}, {"role": "user", "content": issue}]
                continue
            tracer.finish("done")
            return msg.content or ""
        if over_budget(tracer, settings):
            tracer.finish("budget")
            return budget_message(settings)
        messages.append({"role": "assistant", "content": msg.content, "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in calls]})
        for c in calls:
            t1 = time.monotonic()
            result = toolbox.dispatch(c.function.name, c.function.arguments)
            tracer.tool_step(c.function.name, c.function.arguments, result, time.monotonic() - t1)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
    tracer.finish("max_steps")
    return f"STOPPED: reached max steps ({settings.max_steps}) before finishing."
