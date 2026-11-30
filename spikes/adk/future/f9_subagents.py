"""F9: triage agent + per-IP sub-investigator via AgentTool. Is max_llm_calls shared? Can ONE plugin give shared accounting/caps?
Run: ../.venv/bin/python f9_subagents.py"""
import asyncio, pathlib, sys, uuid
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.models import BaseLlm, LlmResponse
from google.adk.models.base_llm import LlmCapabilities
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import AgentTool
from google.genai import types

class Triage(BaseLlm):      # parent: calls sub-investigator for 3 IPs, then answers
    model: str = "triage"
    @property
    def capabilities(self): return LlmCapabilities(output_schema_and_tools=False)
    async def generate_content_async(self, req, stream=False):
        n = sum(1 for c in req.contents for p in c.parts or [] if p.function_response)
        part = types.Part(function_call=types.FunctionCall(id=f"t{n}", name="ip_investigator", args={"request": f"investigate ip #{n}"})) if n < 3 else types.Part(text="triage done")
        yield LlmResponse(content=types.Content(role="model", parts=[part]), usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=10, total_token_count=110))

def noop() -> dict:
    """noop"""
    return {}
class Sub(BaseLlm):         # child: 1 tool call then a text answer = 2 model calls per investigation
    model: str = "sub"
    @property
    def capabilities(self): return LlmCapabilities(output_schema_and_tools=False)
    async def generate_content_async(self, req, stream=False):
        done = any(p.function_response for c in req.contents for p in c.parts or [])
        part = types.Part(text="ip is malicious") if done else types.Part(function_call=types.FunctionCall(id="x", name="noop", args={}))
        yield LlmResponse(content=types.Content(role="model", parts=[part]), usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=100, candidates_token_count=10, total_token_count=110))

class RunBudget(BasePlugin):
    """one plugin = one shared budget for parent + all nested sub-agent runs (plugins propagate into AgentTool runs)."""
    def __init__(self, max_calls):
        super().__init__("run_budget"); self.max_calls, self.calls, self.tokens, self.by_agent = max_calls, 0, 0, {}
    async def before_model_callback(self, *, callback_context, llm_request):
        self.calls += 1; self.by_agent[callback_context.agent_name] = self.by_agent.get(callback_context.agent_name, 0) + 1
        if self.calls > self.max_calls:
            return LlmResponse(content=types.Content(role="model", parts=[types.Part(text="BUDGET EXHAUSTED - stopping")]))
    async def after_model_callback(self, *, callback_context, llm_response):
        if llm_response.usage_metadata: self.tokens += llm_response.usage_metadata.total_token_count or 0

async def go(max_calls, adk_cap):
    sub = LlmAgent(name="ip_investigator", description="Investigates one IP", model=Sub(), tools=[noop])
    parent = LlmAgent(name="triage", model=Triage(), tools=[AgentTool(agent=sub)])
    plug = RunBudget(max_calls)
    r = Runner(app_name="a", agent=parent, session_service=InMemorySessionService(), plugins=[plug], auto_create_session=True)
    try:
        async for _ in r.run_async(user_id="u", session_id=uuid.uuid4().hex, new_message=types.Content(role="user", parts=[types.Part(text="go")]), run_config=RunConfig(max_llm_calls=adk_cap)): pass
        print(f"plugin cap={max_calls:>3} ADK max_llm_calls={adk_cap}: model calls seen={plug.calls} by_agent={plug.by_agent} tokens={plug.tokens}")
    except Exception as e: print(f"plugin cap={max_calls} ADK cap={adk_cap}: raised {type(e).__name__}: {str(e)[:80]}")
asyncio.run(go(100, 4))   # ADK cap=4 per invocation: parent uses 4 calls, each sub-run has its own counter
asyncio.run(go(5, 100))   # plugin cap=5 shared across parent+children
