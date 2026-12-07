"""The raw agent loop: OpenAI SDK + a messages list, no framework (playbook Tuesday task).

Each round: call the model with the tools, run every tool call it asks for, append the results, repeat.
The loop stops when submit_options is accepted, at max_steps, after two plain-text replies, or on an API error.
The Week 2 harness (luna.harness) adds the token/cost caps, loop detection, context trimming, backoff retries and
data-marked tool results; see that module.
"""
from __future__ import annotations

import json
import time

import openai

from . import config, harness, tools
from .tools import Session
from .trace import Tracer

NUDGE = (
    "Your last reply had no tool call. All four tools (list_clashes, inspect_clash, try_fix, submit_options) "
    "are available: call them through tool calls. If you have not verified a fix with try_fix yet, call try_fix now "
    "with your best candidate; otherwise call submit_options to finish."
)


def _ms(t0: float) -> int:
    return int((time.perf_counter() - t0) * 1000)


def _complete(client, model: str, messages: list[dict], echo: bool,
              retries: int = harness.DEFAULT_MODEL_RETRIES, sleep=None, tracer=None, step: int = 0):
    """One chat completion with tools. 429/500/502/503/504 and connection errors are retried with capped
    exponential backoff and jitter (luna.harness.call_with_retry); 400/401 and other errors fail fast."""
    def on_retry(attempt, ex, wait):
        if tracer is not None:
            harness.trace_event(tracer, "model_retry", step=step, attempt=attempt, status=harness.status_of(ex),
                                wait_s=round(wait, 2))
        if echo:
            print(f"      … {harness.status_of(ex)} from the model API, retry {attempt}/{retries} in {wait:.1f} s",
                  flush=True)
    return harness.call_with_retry(
        lambda: client.chat.completions.create(model=model, messages=messages, tools=tools.schemas()),
        retries, sleep=sleep, on_retry=on_retry)


def _parse_args(raw: str | None):
    """Tool arguments arrive as a JSON string. Parse them for the trace; tools.call handles bad JSON itself."""
    try:
        return json.loads(raw or "{}")
    except json.JSONDecodeError:
        return raw


def run_raw(session: Session, request: str, tracer: Tracer, max_steps: int,
            client=None, limits: harness.Limits | None = None, sleep=None) -> tuple[str, int, str | None]:
    """Run the hand-written loop. Returns (stopped_reason, steps, error).

    `client` (an OpenAI-like client), `limits` (harness caps) and `sleep` (retry backoff) are for tests.
    """
    client = client or config.openai_client()
    model = config.settings().model
    limits = limits or harness.Limits.from_settings(max_steps)
    budget = harness.RunBudget(getattr(tracer, "model", None) or model, max_steps,
                               limits.max_tokens, limits.max_cost_usd)
    loops = harness.LoopDetector(limits.max_repeats)
    trim = harness.ContextTrimmer(limits.keep_tool_results, harness.trim_openai,
                                  lambda m: str(m.get("content") or ""), tracer)
    messages: list[dict] = [
        {"role": "system", "content": config.SYSTEM_PROMPT},
        {"role": "user", "content": request},
    ]
    nudged = False
    step = 0
    while step < max_steps:
        reason = budget.exceeded()
        if reason in (harness.MAX_TOKENS, harness.MAX_COST):
            harness.announce_stop(tracer, reason, budget.message(reason), step)
            return reason, step, None
        step += 1
        t0 = time.perf_counter()
        try:
            response = _complete(client, model, trim(messages, step), tracer.echo, limits.model_retries, sleep,
                                 tracer, step)
        except openai.OpenAIError as ex:
            return "error", step - 1, f"{type(ex).__name__}: {ex}"  # steps = model calls that completed
        if not response.choices:
            return "error", step - 1, "model returned no choices"

        message = response.choices[0].message
        calls = message.tool_calls or []
        usage = response.usage
        in_tok = usage.prompt_tokens if usage else None
        out_tok = usage.completion_tokens if usage else None
        budget.add(in_tok, out_tok)
        tracer.model_call(step, _ms(t0), in_tok, out_tok, [c.function.name for c in calls], message.content or "")

        if not calls:
            # A plain-text reply. Nudge once, then give up.
            if nudged:
                return "no_submission", step, None
            nudged = True
            messages.append({"role": "assistant", "content": message.content or ""})
            messages.append({"role": "user", "content": NUDGE})
            continue

        # Echo the assistant turn back exactly, so each tool result can point at its tool_call_id.
        messages.append({
            "role": "assistant",
            "content": message.content or "",
            "tool_calls": [{"id": c.id, "type": "function",
                            "function": {"name": c.function.name, "arguments": c.function.arguments or "{}"}}
                           for c in calls],
        })
        for c in calls:
            t1 = time.perf_counter()
            name, raw_args = c.function.name, c.function.arguments or "{}"
            check = loops.check(name, raw_args)
            if check.action == "stop":
                harness.announce_stop(tracer, harness.LOOP_DETECTED, loops.stop_message(name, check.count), step)
                return harness.LOOP_DETECTED, step, None
            if check.action == "nudge":
                result = loops.nudge_result(name, check)
                harness.trace_event(tracer, "loop_nudge", step=step, name=name, count=check.count)
            else:
                result = tools.call(session, name, raw_args)
                loops.record(name, raw_args, result)
            tracer.tool_call(step, name, _parse_args(c.function.arguments), result, _ms(t1))
            messages.append({"role": "tool", "tool_call_id": c.id, "content": harness.wrap_tool_result(name, result)})

        if session.done:
            return "submitted", step, None

    harness.announce_stop(tracer, harness.MAX_STEPS, budget.message(harness.MAX_STEPS), step)
    return "max_steps", step, None
