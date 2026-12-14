"""Week 1 Tuesday: the agent loop written by hand, with no framework.

model call -> tool calls -> tool results -> repeat, until the model answers or MAX_STEPS.
Two tools only: verify_customer and get_order.
"""

from __future__ import annotations

import json

from ..config import Settings
from ..observability.tracing import Timer, Tracer
from ..tools import Session, call_tool, openai_schemas
from .llm import explain_llm_error, openai_client
from .prompts import RAW_LOOP

RAW_TOOLS = ["verify_customer", "get_order"]


def run_raw_loop(settings: Settings, user_message: str, tracer: Tracer,
                 model: str | None = None) -> str:
    model = model or settings.agent_model
    session = Session(db_path=settings.db_path, today=settings.store_today, tracer=tracer)
    client = openai_client(settings)
    tools = openai_schemas(RAW_TOOLS)
    messages: list[dict] = [
        {"role": "system", "content": RAW_LOOP.format(today=settings.store_today)},
        {"role": "user", "content": user_message},
    ]
    tracer.log("user_message", text=user_message)

    for _ in range(settings.max_steps):
        try:
            with Timer() as t:
                resp = client.chat.completions.create(model=model, messages=messages, tools=tools)
        except Exception as e:  # provider down, rate limited, timed out
            reason = explain_llm_error(e, settings)
            tracer.log("error", where="model_call", message=reason)
            tracer.end(status="llm_error")
            return f"[assistant unavailable] {reason}"

        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        usage = resp.usage
        tracer.model_call(model=model, latency_ms=t.ms,
                          input_tokens=usage.prompt_tokens if usage else 0,
                          output_tokens=usage.completion_tokens if usage else 0,
                          text=msg.content or "",
                          tool_calls=[{"name": c.function.name, "args": c.function.arguments} for c in calls])

        if not calls:  # the model answered: done
            reply = msg.content or ""
            tracer.log("agent_reply", text=reply)
            tracer.end()
            return reply

        # Hand-rolled state: keep the assistant turn, then one tool message per call.
        messages.append({"role": "assistant", "content": msg.content,
                         "tool_calls": [c.model_dump() for c in calls]})
        for c in calls:
            result = call_tool(session, c.function.name, c.function.arguments, allowed=RAW_TOOLS)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": json.dumps(result)})

    tracer.log("error", where="loop", message=f"max steps ({settings.max_steps}) reached")
    tracer.end(status="max_steps")
    return "Sorry, I couldn't finish that. A colleague will follow up with you."
