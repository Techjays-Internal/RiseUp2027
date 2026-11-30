"""Spike B: the agent loop rebuilt on the OpenAI Agents SDK behind the AgentEngine interface.

Kept for reference only (LangGraph was chosen). requirements.txt no longer installs
openai-agents; to run this spike, first: .venv/bin/pip install openai-agents==0.26.1
"""
import asyncio
import json
import os
import time
from typing import Any

import httpx
from agents import (Agent, FunctionTool, ModelSettings, OpenAIChatCompletionsModel, RunHooks,
                    Runner, ToolsToFinalOutputResult, set_tracing_disabled)
from agents.exceptions import MaxTurnsExceeded
from openai import AsyncOpenAI

from standup_copilot.data.agents.prompts import system_prompt
from standup_copilot.data.mappers.openai_tools import to_openai_tools
from standup_copilot.domain.repositories.agent_engine import AgentEngine, AgentOutcome
from standup_copilot.domain.usecases.submission_validator import SUBMIT_TOOL_NAME

MAX_SUBMIT_ATTEMPTS = 2
NUDGE = f"Call {SUBMIT_TOOL_NAME} with your result."
set_tracing_disabled(True)  # no OpenAI key; tracing would try to export


def _ms(start: float) -> int:
    return int((time.monotonic() - start) * 1000)


class _Hooks(RunHooks):
    """Counts model calls (our `steps`) and traces them: on_llm_start/on_llm_end."""

    def __init__(self, tracer, model: str):
        self.tracer, self.model, self.calls, self._t0 = tracer, model, 0, 0.0

    async def on_llm_start(self, context, agent, system_prompt, input_items) -> None:
        self.calls += 1
        self._t0 = time.monotonic()
        self._n = len(input_items)

    async def on_llm_end(self, context, agent, response) -> None:
        u = response.usage
        out = [getattr(i, "model_dump", lambda **k: str(i))(mode="json") for i in response.output]
        self.tracer.log("model", self.model, {"n_items": self._n}, out,
                        tokens_in=u.input_tokens, tokens_out=u.output_tokens,
                        latency_ms=_ms(self._t0))


class AgentsSdkEngine(AgentEngine):
    def __init__(self, base_url: str, api_key: str, model: str, capture: list | None = None):
        self._base_url, self._api_key, self._model = base_url, api_key, model
        self._capture = capture  # optional list: outgoing request bodies, for the report

    def _client(self) -> AsyncOpenAI:
        hooks = {}
        if self._capture is not None:
            async def grab(req: httpx.Request):
                self._capture.append(json.loads(req.content))
            hooks = {"request": [grab]}
        # http_client built per run(): an AsyncClient is bound to the loop of asyncio.run().
        return AsyncOpenAI(base_url=self._base_url, api_key=self._api_key, max_retries=0,
                           timeout=150, http_client=httpx.AsyncClient(timeout=150, event_hooks=hooks))

    def run(self, request, toolbox, validator, tracer) -> AgentOutcome:
        # The SDK is async-first; our interface is sync. asyncio.run per call bridges it.
        return asyncio.run(self._run(request, toolbox, validator, tracer))

    async def _run(self, request, toolbox, validator, tracer) -> AgentOutcome:
        hooks = _Hooks(tracer, self._model)
        try:  # client/Agent construction and the run are all inside the never-raise guard
            return await self._loop(request, toolbox, validator, tracer, hooks)
        except Exception as e:  # transport/model/tool failure -> outcome
            detail = f"{type(e).__name__}: {e}"
            tracer.log("error", "model", None, None, error=detail)
            return AgentOutcome(None, hooks.calls, f"model unavailable: {detail}")

    async def _loop(self, request, toolbox, validator, tracer, hooks) -> AgentOutcome:
        s: dict[str, Any] = {"extraction": None, "error": None, "failed": 0}

        def make_tool(name: str, description: str, schema: dict) -> FunctionTool:
            async def invoke(ctx, raw: str) -> str:
                start = time.monotonic()
                try:
                    args = json.loads(raw) if raw else {}
                except ValueError:
                    args = None
                if not isinstance(args, dict):
                    msg = f'{{"error": "{name}: arguments are not valid JSON"}}'
                    errors = ["arguments are not valid JSON"]
                    result = msg
                elif name != SUBMIT_TOOL_NAME:
                    result = toolbox.execute(name, args)
                    tracer.log("tool", name, args, result, latency_ms=_ms(start))
                    return result
                else:
                    extraction, errors = validator.validate(args, request.transcript)
                    if extraction is not None:
                        s["extraction"] = extraction
                        tracer.log("submit", name, args, "ok", latency_ms=_ms(start))
                        return "ok"
                    result = "; ".join(errors)
                if name == SUBMIT_TOOL_NAME:
                    tracer.log("submit", name, raw, errors, latency_ms=_ms(start), error="; ".join(errors))
                    s["failed"] += 1
                    if s["failed"] >= MAX_SUBMIT_ATTEMPTS:
                        s["error"] = f"submit validation failed: {'; '.join(errors)}"
                else:
                    tracer.log("tool", name, raw, result, error=result)
                return result
            return FunctionTool(name=name, description=description, params_json_schema=schema,
                                on_invoke_tool=invoke, strict_json_schema=False)

        # Generic adapter: reuse the same specs the raw engine sends (incl. submit schema).
        tools = [make_tool(t["function"]["name"], t["function"]["description"],
                           t["function"]["parameters"])
                 for t in to_openai_tools(toolbox, validator)]

        def stop_on_submit(ctx, results) -> ToolsToFinalOutputResult:
            # stop_at_tool_names would also stop on a REJECTED submit; we need retry.
            done = s["extraction"] is not None or s["error"] is not None
            return ToolsToFinalOutputResult(is_final_output=done, final_output="done" if done else None)

        agent = Agent(name="standup", model=OpenAIChatCompletionsModel(self._model, self._client()),
                      instructions=system_prompt("native", to_openai_tools(toolbox, validator)),
                      tools=tools, tool_use_behavior=stop_on_submit,
                      model_settings=ModelSettings(parallel_tool_calls=None))
        items: Any = (f"Meeting date: {request.meeting_date.isoformat()}"
                      f"\n\nTranscript:\n{request.transcript}")
        while True:
            left = request.max_steps - hooks.calls
            if left <= 0:
                return AgentOutcome(None, hooks.calls, "max_steps reached")
            # max_turns == model calls remaining (SDK checks turn > max_turns before each call)
            try:
                res = await Runner.run(agent, items, max_turns=left, hooks=hooks)
            except MaxTurnsExceeded:
                return AgentOutcome(s["extraction"], hooks.calls,
                                    None if s["extraction"] else "max_steps reached")
            if s["extraction"] is not None or s["error"]:
                return AgentOutcome(s["extraction"], hooks.calls, s["error"])
            # Plain-text reply ends an SDK run; the raw loop nudges and continues.
            items = res.to_input_list() + [{"role": "user", "content": NUDGE}]


def from_env(model: str | None = None, capture: list | None = None) -> AgentsSdkEngine:
    return AgentsSdkEngine(os.environ["OPENAI_BASE_URL"], os.environ["OPENAI_API_KEY"],
                           model or os.environ.get("OPENAI_MODEL", "claude"), capture)
