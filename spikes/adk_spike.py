"""Recova on Google's Agent Development Kit (ADK).

The model is reached through LiteLLM, so any OpenAI-compatible endpoint
works (the local SubAPI gateway by default; Gemini in production).
The tools are the same `dispatch()` the raw loop uses, so lender rules are
enforced in code identically. ADK callbacks feed the same trace.
"""

from __future__ import annotations

import asyncio
import json
import time
import warnings

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models.lite_llm import LiteLlm
from google.adk.runners import InMemoryRunner
from google.adk.tools.base_tool import BaseTool
from google.genai import types

from recova import config
from recova.prompts import CALL_CONNECTED, system_prompt
from recova.raw_loop import FALLBACK
from recova.tools import TOOL_SCHEMAS, CallSession, dispatch
from recova.trace import Trace

warnings.filterwarnings("ignore", category=UserWarning)


class PolicyTool(BaseTool):
    """Exposes one Recova tool to ADK using its JSON schema; execution goes through dispatch()."""

    def __init__(self, schema: dict, session: CallSession, trace: Trace):
        super().__init__(name=schema["name"], description=schema["description"])
        self.schema, self.session, self.trace = schema, session, trace

    def _get_declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(name=self.name, description=self.description,
                                         parameters_json_schema=self.schema["parameters"])

    async def run_async(self, *, args: dict, tool_context) -> dict:
        t0 = time.perf_counter()
        result = dispatch(self.session, self.name, args)
        self.trace.tool_call(self.name, dict(args or {}), result, (time.perf_counter() - t0) * 1000)
        return result


class AdkAgent:
    impl = "adk"

    def __init__(self, session: CallSession, trace: Trace):
        self.s, self.trace = session, trace
        self._t0 = 0.0
        self.agent = LlmAgent(
            name="recova",
            model=LiteLlm(model=f"openai/{config.MODEL}", api_base=config.BASE_URL, api_key=config.API_KEY),
            instruction=system_prompt(session),
            tools=[PolicyTool(t, session, trace) for t in TOOL_SCHEMAS],
            before_model_callback=self._before_model,
            after_model_callback=self._after_model,
        )
        self.runner = InMemoryRunner(agent=self.agent, app_name="recova")
        adk_session = asyncio.run(self.runner.session_service.create_session(app_name="recova", user_id=session.account_id))
        self.session_id = adk_session.id
        self.run_config = RunConfig(max_llm_calls=config.MAX_STEPS)

    # ---- tracing hooks
    def _before_model(self, callback_context, llm_request):
        self._t0 = time.perf_counter()
        return None

    def _after_model(self, callback_context, llm_response):
        latency = (time.perf_counter() - self._t0) * 1000
        parts = (llm_response.content.parts if llm_response.content else None) or []
        calls = [{"name": p.function_call.name, "arguments": json.dumps(p.function_call.args or {})}
                 for p in parts if p.function_call]
        text = "".join(p.text for p in parts if p.text) or None
        u = llm_response.usage_metadata
        self.trace.model_call(latency, u and u.prompt_token_count, u and u.candidates_token_count, calls, text)
        return None

    # ---- conversation
    def open_call(self) -> str:
        return self._turn(CALL_CONNECTED)

    def respond(self, borrower_text: str) -> str:
        self.trace.borrower(borrower_text)
        return self._turn(borrower_text)

    def _turn(self, user_text: str) -> str:
        msg = types.Content(role="user", parts=[types.Part(text=user_text)])
        texts: list[str] = []
        try:
            for event in self.runner.run(user_id=self.s.account_id, session_id=self.session_id,
                                         new_message=msg, run_config=self.run_config):
                if event.content and event.content.parts and not event.partial:
                    texts += [p.text for p in event.content.parts if p.text and not p.thought]
        except Exception as e:  # max_llm_calls exceeded, gateway errors: stop this turn cleanly
            self.trace.note(f"turn stopped: {type(e).__name__}: {e}")
            self.trace.agent(FALLBACK)
            return FALLBACK
        text = (texts[-1] if texts else "").strip()
        self.trace.agent(text)
        return text
