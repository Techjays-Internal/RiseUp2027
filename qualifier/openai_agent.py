"""The lead qualifier on the OpenAI Agents SDK (week 1 framework comparison, DECISIONS.md D9, D24).

Same tools, prompt, scoring code (`score_lead`), `finalize()` and trace format as the other builds; only the
agent loop comes from the framework. Claude is reached through subAPI's OpenAI-compatible endpoint
(`OpenAIChatCompletionsModel`), or through LiteLLM with LLM_BACKEND=anthropic.

What the SDK gives us here: tool schemas from Python signatures and docstrings, the loop and turn limit,
lifecycle hooks (used for our traces), `tool_use_behavior` to stop on the submission, guardrails and
human-approval flags (`needs_approval`) that the Week 2 harness could use. Its own tracing exports to OpenAI,
so it is switched off.

Run:  uv run python -m qualifier.cli --agent openai --case gs-01
"""

from __future__ import annotations

import time
from typing import Any, Callable

from agents import (Agent, ModelSettings, OpenAIChatCompletionsModel, RunHooks, Runner, ToolsToFinalOutputResult,
                    function_tool, set_tracing_disabled)
from agents.exceptions import MaxTurnsExceeded
from pydantic import ValidationError

from . import config
from .finalize import capture_score, finalize
from .prompts import INLINE_SYSTEM_PROMPT, user_message
from .tools import TOOL_FUNCS
from .tracing import Tracer

set_tracing_disabled(True)  # the SDK's tracing exports to OpenAI's platform; we write our own JSONL traces


def _model(name: str) -> Any:
    if config.LLM_BACKEND == "anthropic":
        from agents.extensions.models.litellm_model import LitellmModel
        return LitellmModel(model=f"anthropic/{name}")
    from openai import AsyncOpenAI
    client = AsyncOpenAI(base_url=config.SUBAPI_BASE_URL, api_key=config.SUBAPI_API_KEY,
                         max_retries=config.SUBAPI_RETRIES, timeout=config.SUBAPI_TIMEOUT_S)
    return OpenAIChatCompletionsModel(model=name, openai_client=client)


class _TraceHooks(RunHooks):
    """Writes the SDK's lifecycle events into our Tracer."""

    def __init__(self, tracer: Tracer, model: str):
        self.tracer, self.model, self._t = tracer, model, {}

    async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:
        self._t["llm"] = time.perf_counter()

    async def on_llm_end(self, context, agent, response) -> None:
        names = [getattr(o, "name", None) for o in response.output if getattr(o, "type", "") == "function_call"]
        self.tracer.model_call(self.model, response.usage.input_tokens, response.usage.output_tokens,
                               (time.perf_counter() - self._t.pop("llm", time.perf_counter())) * 1000,
                               requested_tools=names)

    async def on_tool_start(self, context, agent, tool) -> None:
        self._t[f"tool:{getattr(context, 'tool_call_id', tool.name)}"] = time.perf_counter()

    async def on_tool_end(self, context, agent, tool, result) -> None:
        t0 = self._t.pop(f"tool:{getattr(context, 'tool_call_id', tool.name)}", time.perf_counter())
        err = result.get("error") if isinstance(result, dict) and "error" in result else None
        self.tracer.tool_call(tool.name, getattr(context, "tool_arguments", None), result,
                              (time.perf_counter() - t0) * 1000, error=err)


def run(email: str, message: str, model: str | None = None, *, tools: dict[str, Callable] | None = None,
        max_steps: int | None = None, tracer: Tracer | None = None) -> dict:
    model = model or config.MODEL
    tools, cap = capture_score(TOOL_FUNCS if tools is None else tools)
    tracer = tracer or Tracer("openai", model, meta={"email": email})
    state: dict[str, Any] = {"result": None, "status": "no_submit"}

    def submit_qualification(reasons: list[str], outreach_draft: str | None = None) -> str:
        """Submit your reasons and the email draft. Call exactly once, as your last action, after score_lead.

        Args:
            reasons: 2 to 6 short reasons, each citing evidence (field=value or a quote from the message).
            outreach_draft: the email of the type score_lead returned; null when the type is "none".
        """
        try:
            result, status = finalize(email, {"reasons": reasons, "outreach_draft": outreach_draft}, cap)
        except ValidationError as e:
            return f"Schema validation failed, fix and resubmit: {e.errors()[:5]}"
        if status == "no_score":
            return "No score yet. Call score_lead first, then submit again."
        state["result"], state["status"] = result, "ok"
        return "accepted"

    def stop_when_accepted(context, results) -> ToolsToFinalOutputResult:
        return ToolsToFinalOutputResult(is_final_output=state["status"] == "ok", final_output=state["result"])

    agent = Agent(
        name="lead-qualifier",
        instructions=INLINE_SYSTEM_PROMPT,
        model=_model(model),
        model_settings=ModelSettings(),  # no max_tokens: subAPI cannot honour it
        tools=[function_tool(fn, strict_mode=False) for fn in tools.values()]
              + [function_tool(submit_qualification, strict_mode=False)],
        tool_use_behavior=stop_when_accepted,
    )
    try:
        Runner.run_sync(agent, user_message(email, message), max_turns=max_steps or config.MAX_STEPS,
                        hooks=_TraceHooks(tracer, model))
    except MaxTurnsExceeded:
        if state["status"] != "ok":
            state["status"] = "max_steps"
        tracer.emit("error", where="agent", error="max turns hit")
    except Exception as e:  # keep the eval runner alive; the full error is in the trace
        state["status"] = "error"
        tracer.emit("error", where="agent", error=f"{type(e).__name__}: {e}")
    if state["status"] == "no_submit" and "score_lead" not in tools:
        state["status"] = "no_score"
    summary = tracer.end(state["status"], output=state["result"])
    return {"result": state["result"], "status": state["status"], "trace": summary}
