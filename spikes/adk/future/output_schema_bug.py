"""Probe: output_schema + tools in one LlmAgent (non-Gemini-Vertex => ADK injects set_model_response tool)."""
import asyncio, json, sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from datetime import datetime
from typing import AsyncGenerator
from pydantic import BaseModel
from google.adk.agents import LlmAgent
from google.adk.models import BaseLlm, LlmResponse
from google.adk.models.base_llm import LlmCapabilities
from google.adk.runners import InMemoryRunner
from google.genai import types

class Fake(BaseLlm):
    model: str = "fake"; payload: dict = {}
    @property
    def capabilities(self): return LlmCapabilities(output_schema_and_tools=False)
    async def generate_content_async(self, req, stream=False) -> AsyncGenerator[LlmResponse, None]:
        names = [p.function_call.name for c in req.contents for p in c.parts or [] if p.function_call]
        part = (types.Part(function_call=types.FunctionCall(id="a", name="ping", args={})) if not names else
                types.Part(function_call=types.FunctionCall(id="b", name="set_model_response", args=self.payload)))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))

def ping() -> dict:
    """ping"""
    return {"ok": True}

class WithDt(BaseModel):
    summary: str
    seen: datetime
class NoDt(BaseModel):
    summary: str

async def go(schema, payload):
    a = LlmAgent(name="a", model=Fake(payload=payload), tools=[ping], output_schema=schema)
    r = InMemoryRunner(agent=a, app_name="x"); s = await r.session_service.create_session(app_name="x", user_id="u")
    async for ev in r.run_async(user_id="u", session_id=s.id, new_message=types.Content(role="user", parts=[types.Part(text="hi")])):
        if ev.is_final_response(): return ev.content.parts[0].text

for name, schema, payload in [("NoDt", NoDt, {"summary": "ok"}), ("WithDt", WithDt, {"summary": "ok", "seen": "2020-07-18T10:00:00Z"})]:
    try: print(name, "->", asyncio.run(go(schema, payload)))
    except Exception as e: print(name, "-> FAILED", type(e).__name__, str(e)[:100])
