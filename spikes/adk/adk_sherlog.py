"""ADK adapter for Sherlog: wraps ToolBox tools, a scripted fake BaseLlm, and investigate(period).

Structured output: output_schema=ReportBody WITH tools. For non-Vertex-Gemini models ADK injects an internal
`set_model_response` tool (the model's final answer arrives as its args, validated against ReportBody).
"""
from __future__ import annotations

import json
import uuid
from typing import Any, AsyncGenerator

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models import BaseLlm, LlmRequest, LlmResponse
from google.adk.models.base_llm import LlmCapabilities
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import BaseTool
from google.genai import types

from agent.prompts import SYSTEM_PROMPT, USER_TEMPLATE
from agent.schemas import Period, ReportBody
from agent.tools import ToolBox, _clean
from evals.fake_model import ScriptedModel


class SherlogTool(BaseTool):
    """One ToolBox entry exposed to ADK, with OUR pydantic JSON schema (identical to what the raw loop sends)."""

    def __init__(self, toolbox: ToolBox, name: str):
        desc, model, _ = toolbox.registry[name]
        super().__init__(name=name, description=desc)
        self.toolbox, self.args_model = toolbox, model

    def _get_declaration(self) -> types.FunctionDeclaration:
        return types.FunctionDeclaration(name=self.name, description=self.description,
                                         parameters_json_schema=_clean(self.args_model.model_json_schema()))

    async def run_async(self, *, args: dict[str, Any], tool_context) -> Any:
        return self.toolbox.call(self.name, args)


class SubmitReportTool(BaseTool):
    """Terminal submit_report tool: validates ReportBody, rejects unknown request IDs, ends the run.
    Used instead of LlmAgent(output_schema=...) because ADK 2.15.1's set_model_response workaround
    json.dumps() a python-mode model_dump -> TypeError on our datetime fields (see future/output_schema_bug.py)."""

    def __init__(self, known_ids=None):
        super().__init__(name="submit_report",
                         description="Submit the final investigation report. Call exactly once, when you can answer.")
        self.report: ReportBody | None = None
        self.known_ids, self.rejections = known_ids, 0

    def _get_declaration(self):
        return types.FunctionDeclaration(name=self.name, description=self.description,
                                         parameters_json_schema=ReportBody.model_json_schema())

    async def run_async(self, *, args, tool_context):
        try:
            rep = ReportBody(**args)
        except Exception as e:
            self.rejections += 1
            return {"error": f"report does not match the schema: {str(e)[:200]}", "hint": "fix it and call submit_report again"}
        cited = set(rep.evidence) | {i for c in rep.campaigns for i in c.evidence}
        if self.known_ids and cited and self.rejections < 2:
            bad = sorted(cited - self.known_ids(sorted(cited)))
            if bad:
                self.rejections += 1
                return {"error": f"these request IDs do not exist in the window: {bad[:10]}"}
        self.report = rep
        tool_context.actions.skip_summarization = True   # ends the run without another LLM call
        return {"status": "report accepted"}


def to_openai_history(req: LlmRequest) -> list[dict]:
    """ADK contents -> the OpenAI-style message list that evals.fake_model.ScriptedModel reads."""
    hist: list[dict] = []
    for c in req.contents:
        for p in c.parts or []:
            if p.function_call:
                name = p.function_call.name
                hist.append({"role": "assistant", "tool_calls": [{"id": p.function_call.id, "function": {
                    "name": name, "arguments": json.dumps(p.function_call.args or {})}}]})
            elif p.function_response:
                hist.append({"role": "tool", "tool_call_id": p.function_response.id,
                             "content": json.dumps(p.function_response.response, default=str)})
    return hist


class ScriptedLlm(BaseLlm):
    """Replays evals.fake_model.ScriptedModel's policy as an ADK model. No network, no credentials."""
    model: str = "scripted"
    policy: Any = None  # callable(messages=[...]) -> response namespace; defaults to ScriptedModel
    calls: int = 0

    @property
    def capabilities(self) -> LlmCapabilities:
        return LlmCapabilities(output_schema_and_tools=False)

    @classmethod
    def supported_models(cls) -> list[str]:
        return [r"scripted"]

    async def generate_content_async(self, llm_request: LlmRequest, stream: bool = False) -> AsyncGenerator[LlmResponse, None]:
        self.calls += 1
        policy = self.policy or ScriptedModel()
        msg = policy(messages=to_openai_history(llm_request)).choices[0].message
        if msg.tool_calls:
            c = msg.tool_calls[0]
            name = c.function.name
            part = types.Part(function_call=types.FunctionCall(id=f"call-{uuid.uuid4().hex[:8]}", name=name,
                                                               args=json.loads(c.function.arguments)))
        else:
            part = types.Part(text="no further action")
        yield LlmResponse(content=types.Content(role="model", parts=[part]),
                          usage_metadata=types.GenerateContentResponseUsageMetadata(
                              prompt_token_count=100, candidates_token_count=20, total_token_count=120))


def build_agent(toolbox: ToolBox, model, submit: SubmitReportTool, **kw) -> LlmAgent:
    kw.setdefault("instruction", SYSTEM_PROMPT)
    return LlmAgent(name="sherlog", model=model,
                    tools=[SherlogTool(toolbox, n) for n in toolbox.registry] + [submit], **kw)


async def investigate_async(period: Period, store, model, *, max_steps: int = 20, agent_kw: dict | None = None,
                            session_service=None, user_id="sherlog", on_event=None) -> tuple[ReportBody | None, list]:
    toolbox = ToolBox(store, period.start, period.end)
    def known(ids):
        ph = ",".join("?" * len(ids))
        return {r[0] for r in store.rows(f"SELECT request_id FROM requests WHERE request_id IN ({ph})", ids)}
    submit = SubmitReportTool(known)
    agent = build_agent(toolbox, model, submit, **(agent_kw or {}))
    runner = Runner(app_name="sherlog", agent=agent, session_service=session_service or InMemorySessionService(),
                    auto_create_session=True)
    msg = types.Content(role="user", parts=[types.Part(text=USER_TEMPLATE.format(
        start=period.start.isoformat(), end=period.end.isoformat()))])
    events = []
    async for ev in runner.run_async(user_id=user_id, session_id=uuid.uuid4().hex, new_message=msg,
                                     run_config=RunConfig(max_llm_calls=max_steps)):
        events.append(ev)
        if on_event:
            on_event(ev)
    return submit.report, events


def trajectory(events) -> list[tuple[str, dict]]:
    """Ordered tool-call trajectory, straight from the event log."""
    return [(p.function_call.name, dict(p.function_call.args or {})) for e in events
            for p in (e.content.parts if e.content and e.content.parts else []) if p.function_call]
