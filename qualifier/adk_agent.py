"""The lead qualifier on Google's Agent Development Kit (ADK) (week 1 framework comparison, D9, D24).

Same tools, prompt, scoring code (`score_lead`), `finalize()` and trace format as the other builds; only the
agent loop comes from the framework. ADK is built for Gemini; other models go through its LiteLLM wrapper,
here pointed at subAPI's OpenAI-compatible endpoint (or at Anthropic with LLM_BACKEND=anthropic).

What ADK gives us here: tool declarations from Python signatures and docstrings, the loop with an LLM-call
limit, before/after callbacks on every model and tool call (used for our traces, and where Week 2 guards
could go), sessions and state, tool confirmation for human approval, multi-agent workflows.

Run:  uv run python -m qualifier.cli --agent adk --case gs-01
"""

from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Callable

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.genai import types
from pydantic import ValidationError

from . import config
from .finalize import capture_score, finalize
from .prompts import INLINE_SYSTEM_PROMPT, user_message
from .tools import TOOL_FUNCS
from .tracing import Tracer

APP = "lead-qualifier"


def _model(name: str) -> Any:
    if config.LLM_BACKEND == "anthropic":
        return LiteLlm(model=f"anthropic/{name}")
    return LiteLlm(model=f"openai/{name}", api_base=config.SUBAPI_BASE_URL, api_key=config.SUBAPI_API_KEY,
                   num_retries=config.SUBAPI_RETRIES, timeout=config.SUBAPI_TIMEOUT_S)


def run(email: str, message: str, model: str | None = None, *, tools: dict[str, Callable] | None = None,
        max_steps: int | None = None, tracer: Tracer | None = None) -> dict:
    model = model or config.MODEL
    tools, cap = capture_score(TOOL_FUNCS if tools is None else tools)
    tracer = tracer or Tracer("adk", model, meta={"email": email})
    state: dict[str, Any] = {"result": None, "status": "no_submit"}
    started: dict[str, float] = {}

    def submit_qualification(reasons: list[str], outreach_draft: str = "", tool_context: Any = None) -> str:
        """Submit your reasons and the email draft. Call exactly once, as your last action, after score_lead.

        Args:
            reasons: 2 to 6 short reasons, each citing evidence (field=value or a quote from the message).
            outreach_draft: the email of the type score_lead returned; empty when the type is "none".
        """
        try:
            result, status = finalize(email, {"reasons": reasons, "outreach_draft": outreach_draft or None}, cap)
        except ValidationError as e:
            return f"Schema validation failed, fix and resubmit: {e.errors()[:5]}"
        if status == "no_score":
            return "No score yet. Call score_lead first, then submit again."
        state["result"], state["status"] = result, "ok"
        if tool_context is not None:
            tool_context.actions.skip_summarization = True  # stop here: no extra model call after the submission
        return "accepted"

    # --- callbacks: ADK's hook points, used to write our standard trace ---
    def before_model(ctx, llm_request):
        started["llm"] = time.perf_counter()

    def after_model(ctx, llm_response):
        u = llm_response.usage_metadata
        parts = (llm_response.content.parts if llm_response.content else None) or []
        tracer.model_call(model, int(getattr(u, "prompt_token_count", 0) or 0),
                          int(getattr(u, "candidates_token_count", 0) or 0),
                          (time.perf_counter() - started.pop("llm", time.perf_counter())) * 1000,
                          requested_tools=[p.function_call.name for p in parts if p.function_call])

    def before_tool(tool, args, ctx):
        started[f"tool:{getattr(ctx, 'function_call_id', tool.name)}"] = time.perf_counter()

    def after_tool(tool, args, ctx, tool_response):
        t0 = started.pop(f"tool:{getattr(ctx, 'function_call_id', tool.name)}", time.perf_counter())
        err = tool_response.get("error") if isinstance(tool_response, dict) and "error" in tool_response else None
        tracer.tool_call(tool.name, args, tool_response, (time.perf_counter() - t0) * 1000, error=err)

    agent = LlmAgent(
        name="lead_qualifier", model=_model(model), instruction=INLINE_SYSTEM_PROMPT,
        tools=list(tools.values()) + [submit_qualification],
        before_model_callback=before_model, after_model_callback=after_model,
        before_tool_callback=before_tool, after_tool_callback=after_tool,
    )

    async def go() -> None:
        runner = InMemoryRunner(agent=agent, app_name=APP)
        session = await runner.session_service.create_session(app_name=APP, user_id="eval", session_id=uuid.uuid4().hex)
        msg = types.Content(role="user", parts=[types.Part(text=user_message(email, message))])
        async for _ in runner.run_async(user_id="eval", session_id=session.id, new_message=msg,
                                        run_config=RunConfig(max_llm_calls=max_steps or config.MAX_STEPS)):
            if state["status"] == "ok":
                break

    try:
        asyncio.run(go())
    except Exception as e:  # includes the LLM-call limit; keep the eval runner alive
        if state["status"] != "ok":
            state["status"] = "max_steps" if "LlmCallsLimit" in type(e).__name__ else "error"
        tracer.emit("error", where="agent", error=f"{type(e).__name__}: {e}")
    if state["status"] == "no_submit" and "score_lead" not in tools:
        state["status"] = "no_score"
    summary = tracer.end(state["status"], output=state["result"])
    return {"result": state["result"], "status": state["status"], "trace": summary}
