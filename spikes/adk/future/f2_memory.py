"""F2: campaign memory across windows. (A) our own CampaignStore (swappable interface, zero ADK) injected via instruction;
(B) ADK session state (user: scope) in SQLite, read by a NEW runner. Also: dedup of already-reported campaigns = our code.
Run: ../.venv/bin/python f2_memory.py"""
import asyncio, json, pathlib, sys, uuid
from typing import Protocol
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.apps import App
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.genai import types
from adk_sherlog import ScriptedLlm, SherlogTool, SubmitReportTool, build_agent, investigate_async
from agent.prompts import SYSTEM_PROMPT
from agent.schemas import Period
from agent.store import LogStore, parse_time
from agent.tools import ToolBox

CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")
HERE = pathlib.Path(__file__).parent

# ---- (A) our store: interface + JSON-file impl (swap for a DB), fingerprint dedup --------------------------------
class CampaignStore(Protocol):
    def known(self) -> list[dict]: ...
    def add(self, c: dict) -> None: ...
class JsonCampaignStore:
    def __init__(self, path): self.p = pathlib.Path(path); self.d = json.loads(self.p.read_text()) if self.p.exists() else {}
    def known(self): return list(self.d.values())
    def add(self, c): self.d[fp(c)] = c; self.p.write_text(json.dumps(self.d, default=str))
def fp(c): return f"{','.join(sorted(c['source_ips']))}|{c['technique']}"

class SeenModel(ScriptedLlm):
    """records the instruction the model was given"""
    async def generate_content_async(self, req, stream=False):
        seen.append(str(req.config.system_instruction))
        async for r in super().generate_content_async(req, stream): yield r
seen: list[str] = []

async def window(label, mem: CampaignStore):
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    ctx = "\n\nKnown campaigns from earlier windows (do not report again unless still active):\n" + json.dumps(mem.known(), default=str)
    rep, _ = await investigate_async(period, store, SeenModel(), agent_kw={"instruction": SYSTEM_PROMPT + ctx})
    new = [c.model_dump(mode="json") for c in rep.campaigns if fp(c.model_dump(mode="json")) not in {fp(k) for k in mem.known()}]
    for c in new: mem.add(c)
    print(f"(A) {label}: model saw known-campaign memory={'Known campaigns' in seen[-1] and len(mem.known())>len(new)}, campaigns={len(rep.campaigns)}, NEW (alert)={len(new)}")

# ---- (B) ADK session state with user: scope, persisted by SqliteSessionService ----------------------------------
class StateSubmit(SubmitReportTool):
    async def run_async(self, *, args, tool_context):
        out = await super().run_async(args=args, tool_context=tool_context)
        if self.report:
            tool_context.state["user:campaigns"] = [c.model_dump(mode="json") for c in self.report.campaigns]
        return out

def runner_b():
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    tb = ToolBox(store, parse_time(key["period"]["start"]), parse_time(key["period"]["end"]))
    ag = build_agent(tb, SeenModel(), StateSubmit(), instruction=lambda ctx: SYSTEM_PROMPT + "\nKnown: " + json.dumps(ctx.state.get("user:campaigns", [])))
    return Runner(app_name="sherlog", agent=ag, session_service=SqliteSessionService(str(HERE / "f2.db")))

async def window_b(label):
    r = runner_b(); sid = uuid.uuid4().hex
    await r.session_service.create_session(app_name="sherlog", user_id="ops", session_id=sid)
    async for _ in r.run_async(user_id="ops", session_id=sid, new_message=types.Content(role="user", parts=[types.Part(text="go")])): pass
    print(f"(B) {label}: instruction contained prior campaigns: {'Known: [{' in seen[-1]}")

async def main():
    p = HERE / "f2_campaigns.json"; p.unlink(missing_ok=True); (HERE / "f2.db").unlink(missing_ok=True)
    mem = JsonCampaignStore(p)
    await window("window N-1", mem); await window("window N  ", JsonCampaignStore(p))   # fresh store object = like a new process
    await window_b("window N-1"); await window_b("window N  ")
asyncio.run(main())
