"""F1: propose_block pauses for human approval; state in SQLite; resumed in a NEW process.
Usage: f1_approval.py start | f1_approval.py resume approve|deny | f1_approval.py eval   (DB: ./f1.db)"""
import asyncio, json, os, pathlib, sys, uuid
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.apps import App, ResumabilityConfig
from google.adk.models import BaseLlm, LlmResponse
from google.adk.models.base_llm import LlmCapabilities
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.adk.tools import BaseTool
from google.genai import types

DB = pathlib.Path(__file__).with_name("f1.db"); APPLIED = pathlib.Path(__file__).with_name("f1_applied.jsonl")
PID = os.getpid()

class ProposeBlock(BaseTool):
    def __init__(self, auto_deny=False):
        super().__init__(name="propose_block", description="Propose blocking an IP. Never applied without human approval.")
        self.auto_deny = auto_deny
    def _get_declaration(self):
        return types.FunctionDeclaration(name=self.name, description=self.description, parameters_json_schema={
            "type": "object", "properties": {"ip": {"type": "string"}, "ttl_hours": {"type": "integer"}}, "required": ["ip", "ttl_hours"]})
    async def check_require_confirmation(self, args, tool_context): return True   # remediation ALWAYS needs a human
    async def run_async(self, *, args, tool_context):
        if self.auto_deny:                         # eval mode: never reaches here with a human; record + deny
            return {"status": "auto_denied_in_eval", **args}
        APPLIED.open("a").write(json.dumps({"pid": os.getpid(), **args}) + "\n")   # the (simulated) side effect
        return {"status": "queued_for_waf", **args}

class Script(BaseLlm):
    model: str = "script"
    @property
    def capabilities(self): return LlmCapabilities(output_schema_and_tools=False)
    async def generate_content_async(self, req, stream=False):
        names = [p.function_call.name for c in req.contents for p in c.parts or [] if p.function_call]
        if "propose_block" not in names: fc = types.FunctionCall(id="pb1", name="propose_block", args={"ip": "203.0.113.9", "ttl_hours": 24})
        else:
            last = [p.function_response for c in req.contents for p in c.parts or [] if p.function_response and p.function_response.name == "propose_block"]
            fc = None
        part = types.Part(function_call=fc) if fc else types.Part(text="final: tool said " + json.dumps(last[-1].response))
        yield LlmResponse(content=types.Content(role="model", parts=[part]))

def runner(auto_deny=False):
    agent = LlmAgent(name="sherlog", model=Script(), instruction="x", tools=[ProposeBlock(auto_deny)])
    app = App(name="sherlog", root_agent=agent, resumability_config=ResumabilityConfig(is_resumable=True))
    return Runner(app=app, session_service=SqliteSessionService(str(DB)))

async def start():
    r = runner(); await r.session_service.create_session(app_name="sherlog", user_id="u", session_id="s1")
    async for ev in r.run_async(user_id="u", session_id="s1", new_message=types.Content(role="user", parts=[types.Part(text="investigate")])):
        for p in (ev.content.parts if ev.content else []):
            if p.function_call: print(f"[pid {PID}] event: call {p.function_call.name} id={p.function_call.id} args={p.function_call.args}")
            if p.function_response: print(f"[pid {PID}] event: response {p.function_response.name} {p.function_response.response}")
            if p.text: print(f"[pid {PID}] text: {p.text}")
    print(f"[pid {PID}] process exiting; applied side effects so far:", APPLIED.read_text() if APPLIED.exists() else "none")

async def resume(decision):
    r = runner(); svc = r.session_service
    sess = await svc.get_session(app_name="sherlog", user_id="u", session_id="s1")
    req = [(e, p.function_call) for e in sess.events for p in (e.content.parts if e.content else []) if p.function_call and p.function_call.name == "adk_request_confirmation"]
    ev, fc = req[-1]
    print(f"[pid {PID}] found pending confirmation {fc.id} in persisted session ({len(sess.events)} events); decision={decision}")
    reply = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(
        id=fc.id, name="adk_request_confirmation", response={"confirmed": decision == "approve"}))])
    async for e in r.run_async(user_id="u", session_id="s1", new_message=reply, invocation_id=ev.invocation_id):
        for p in (e.content.parts if e.content else []):
            if p.function_response: print(f"[pid {PID}] event: response {p.function_response.name} {p.function_response.response}")
            if p.text: print(f"[pid {PID}] text: {p.text}")
    print(f"[pid {PID}] applied side effects:", APPLIED.read_text() if APPLIED.exists() else "none")

async def eval_mode():
    r = runner(auto_deny=True); await r.session_service.create_session(app_name="sherlog", user_id="u", session_id="e1")
    async def deny_all():
        pass
    # In eval runs the harness answers every confirmation request with confirmed=False and records it.
    msg = types.Content(role="user", parts=[types.Part(text="investigate")]); recorded = []
    while msg:
        nxt = None
        async for ev in r.run_async(user_id="u", session_id="e1", new_message=msg):
            for p in (ev.content.parts if ev.content else []):
                if p.function_call and p.function_call.name == "adk_request_confirmation":
                    recorded.append(p.function_call.args); nxt = (p.function_call.id, ev.invocation_id)
                if p.text: print("final:", p.text)
        if nxt:
            msg = types.Content(role="user", parts=[types.Part(function_response=types.FunctionResponse(id=nxt[0], name="adk_request_confirmation", response={"confirmed": False}))])
            async for ev in r.run_async(user_id="u", session_id="e1", new_message=msg, invocation_id=nxt[1]):
                for p in (ev.content.parts if ev.content else []):
                    if p.text: print("final:", p.text)
        msg = None
    print("recorded denials:", recorded)

if __name__ == "__main__":
    a = sys.argv[1]
    if a == "start":
        DB.unlink(missing_ok=True); APPLIED.unlink(missing_ok=True); asyncio.run(start())
    elif a == "resume": asyncio.run(resume(sys.argv[2]))
    else: DB.unlink(missing_ok=True); APPLIED.unlink(missing_ok=True); asyncio.run(eval_mode())
