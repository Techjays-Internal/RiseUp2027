"""Hand-written agent loop, no framework (week 1 baseline).

model call -> tool calls -> tool results -> repeat, until submit_decision or max steps.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable

import openai
from openai import OpenAI

from .config import Settings
from .prompts import SYSTEM_PROMPT, user_message
from .resilience import call_with_retries
from .tools import TOOL_SCHEMAS, call_tool, is_system_fault, validate_decision
from .trace import Trace, ms_since

NUDGE = "Finish by calling submit_decision with your decision."


def tool_kwargs(settings: Settings, trace: Trace, step: int, name: str) -> dict:
    """call_tool settings shared by both engines: timeout, retries, faults, retries traced."""
    return {"timeout_s": settings.tool_timeout_s, "retries": settings.tool_retries,
            "fault_set": settings.faults, "on_retry": trace.retry_logger(step, f"tool:{name}")}


def tool_faults(trace: Trace) -> int:
    """Tool calls in this run that ended in a system fault (allows HOLD, SYSTEM_ERROR)."""
    return sum(1 for s in trace.steps if s["type"] == "tool_call" and is_system_fault(s.get("error")))


def run_agent(invoice_path: str, settings: Settings,
              on_event: Callable[[dict], None] | None = None) -> Trace:
    client = OpenAI(base_url=settings.base_url, api_key=settings.api_key,
                    timeout=settings.timeout_s, max_retries=0)
    trace = Trace(engine="raw_loop", model=settings.model, invoice=invoice_path, on_event=on_event,
                  price_in_per_mtok=settings.price_in_per_mtok,
                  price_out_per_mtok=settings.price_out_per_mtok,
                  faults=[f"{t}={m}" for t, m in settings.faults] or None)
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_message(invoice_path)},
    ]

    for step in range(1, settings.max_steps + 1):
        t0 = time.perf_counter()
        try:
            resp = call_with_retries(
                lambda: client.chat.completions.create(
                    model=settings.model, messages=messages, tools=TOOL_SCHEMAS, tool_choice="auto"),
                retries=settings.max_retries, base_s=settings.retry_base_s,
                on_retry=trace.retry_logger(step, "model"))
        except openai.APIError as e:
            trace.add(step=step, type="model_call", latency_ms=ms_since(t0), error=str(e))
            return trace.finish("error", error=f"model call failed: {e}")

        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        trace.add(
            step=step, type="model_call", latency_ms=ms_since(t0),
            prompt_tokens=resp.usage.prompt_tokens if resp.usage else None,
            completion_tokens=resp.usage.completion_tokens if resp.usage else None,
            finish_reason=resp.choices[0].finish_reason, served_model=getattr(resp, "model", None),
            content=msg.content,
            tool_calls=[{"name": c.function.name, "arguments": c.function.arguments} for c in calls],
        )
        messages.append({
            "role": "assistant", "content": msg.content or "",
            **({"tool_calls": [{"id": c.id, "type": "function",
                                "function": {"name": c.function.name,
                                             "arguments": c.function.arguments}}
                               for c in calls]} if calls else {}),
        })

        if not calls:  # answered in prose instead of acting
            messages.append({"role": "user", "content": NUDGE})
            continue

        for call in calls:
            t1 = time.perf_counter()
            name, raw = call.function.name, call.function.arguments
            if name == "submit_decision":
                decision, err = validate_decision(raw, invoice_path, tool_faults(trace))
                trace.add(step=step, type="tool_call", name=name, arguments=raw,
                          latency_ms=ms_since(t1), result=decision, error=err)
                if err is None:
                    return trace.finish("completed", decision=decision)
                result = {"error": f"decision rejected: {err}. Fix it and call submit_decision again."}
            else:
                result, err = call_tool(name, raw, **tool_kwargs(settings, trace, step, name))
                trace.add(step=step, type="tool_call", name=name, arguments=raw,
                          latency_ms=ms_since(t1), result=result, error=err)
            messages.append({"role": "tool", "tool_call_id": call.id,
                             "content": json.dumps(result)})

    return trace.finish("max_steps_exceeded",
                        error=f"no valid decision after {settings.max_steps} model calls")
