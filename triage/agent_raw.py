"""The hand-written agent loop: no framework.

model call -> tool calls -> tool results -> repeat, until submit_report or max_steps.
Everything a framework would do for you (state, retries, schemas, tracing) is visible here,
which is the point of writing it first.
"""
from __future__ import annotations

import json
import time

from . import llm
from .tools import TOOLS, check_report, run_tool
from .trace import Trace
from .world import SCENARIOS, World

SYSTEM_PROMPT = """You are an on-call triage assistant for a small e-commerce platform:
checkout-api (calls payments-gw and inventory-svc, stores orders in orders-db, caches in cache),
running on Kubernetes (k8s, ingress, coredns, cert-manager logs are available).

A page has fired. Investigate with the tools and find the root cause.
- Work like an experienced SRE: confirm the alert, find when it started, check what changed,
  and follow errors to the component that is actually failing. The alerted service is often a victim.
- Some WARN and ERROR lines are normal background noise. Prefer signals that start when the incident starts.
- You only have read-only tools. Do not claim you executed any fix.
- Be efficient: you have at most {max_steps} steps.
- Finish by calling submit_report once. Evidence must be exact quotes copied from tool results."""

NUDGE = "Continue the investigation with a tool call, or call submit_report to finish."


def run(scenario: str, model: str | None = None, max_steps: int = 15, trace: Trace | None = None,
        client=None) -> dict:
    """Investigate one scenario. Returns {"status", "report", "steps", "totals"}."""
    world = World(SCENARIOS / scenario)
    trace = trace or Trace()
    client = client or llm.make_client()
    model = model or llm.DEFAULT_MODEL
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT.format(max_steps=max_steps)},
        {"role": "user", "content": "Current time: 2026-12-01 10:00 UTC. Alert:\n" + json.dumps(world.alert, indent=1)},
    ]
    trace.add("start", scenario=scenario, model=model, max_steps=max_steps)

    for step in range(1, max_steps + 1):
        try:
            resp, latency, attempts = llm.chat(client, model=model, messages=messages, tools=TOOLS, tool_choice="required")
        except Exception as e:  # noqa: BLE001 - recorded, then the run ends
            trace.add("error", step=step, error=f"{type(e).__name__}: {e}")
            return _finish(trace, "error", None, step)
        msg = resp.choices[0].message
        calls = msg.tool_calls or []
        usage = resp.usage
        trace.add("model_call", step=step, model=model, latency_ms=latency, attempts=attempts,
                  prompt_tokens=usage.prompt_tokens if usage else None,
                  completion_tokens=usage.completion_tokens if usage else None,
                  text=msg.content, tool_calls=[c.function.name for c in calls])

        if not calls:  # the model answered in prose; push it back to the tools
            messages.append({"role": "assistant", "content": msg.content or ""})
            messages.append({"role": "user", "content": NUDGE})
            continue

        messages.append({"role": "assistant", "content": msg.content, "tool_calls": [
            {"id": c.id, "type": "function", "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in calls]})
        report = None
        for c in calls:
            t0 = time.perf_counter()
            if c.function.name == "submit_report":
                args = _json(c.function.arguments)
                problems = check_report(args) if isinstance(args, dict) else ["arguments must be a JSON object"]
                result = "Report accepted." if not problems else "Report rejected: " + "; ".join(problems) + ". Fix and resubmit."
                if not problems:
                    report = args
            else:
                result = run_tool(world, c.function.name, c.function.arguments)
            trace.add("tool_call", step=step, name=c.function.name, args=c.function.arguments,
                      latency_ms=round((time.perf_counter() - t0) * 1000), result=result)
            messages.append({"role": "tool", "tool_call_id": c.id, "content": result})
        if report:
            return _finish(trace, "submitted", report, step)

    return _finish(trace, "max_steps", None, max_steps)


def _finish(trace: Trace, status: str, report: dict | None, steps: int) -> dict:
    totals = trace.totals()
    trace.add("final", status=status, report=report, steps=steps, totals=totals)
    return {"status": status, "report": report, "steps": steps, "totals": totals}


def _json(raw: str):
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return None
