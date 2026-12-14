"""F3: crash mid-run (os._exit, real process death) then resume in a new process from a SQLite session; idempotency via
deterministic session_id; dedup of already-reported campaigns is plain code (see f2_memory.py).
Usage: f3_crash_resume.py crash | resume | rerun-completed"""
import asyncio, json, os, pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.agents.run_config import RunConfig
from google.adk.apps import App, ResumabilityConfig
from google.adk.runners import Runner
from google.adk.sessions.sqlite_session_service import SqliteSessionService
from google.genai import types
from adk_sherlog import ScriptedLlm, SubmitReportTool, build_agent
from agent.prompts import USER_TEMPLATE
from agent.schemas import Period
from agent.store import LogStore, parse_time
from agent.tools import ToolBox

HERE = pathlib.Path(__file__).parent; DB = HERE / "f3.db"; TOOLLOG = HERE / "f3_toolcalls.log"
CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")

class CrashingLlm(ScriptedLlm):
    crash_on_call: int = 0          # os._exit on this (1-based) model call, like kill -9
    async def generate_content_async(self, req, stream=False):
        n = sum(1 for _ in TOOLLOG.open()) if TOOLLOG.exists() else 0
        if self.crash_on_call and n >= self.crash_on_call:
            print(f"[pid {os.getpid()}] simulated crash after {n} tool calls"); sys.stdout.flush(); os._exit(1)
        async for r in super().generate_content_async(req, stream): yield r

class LoggedToolBox(ToolBox):
    def call(self, name, arguments):
        TOOLLOG.open("a").write(f"{os.getpid()} {name}\n"); return super().call(name, arguments)

def make(crash_after):
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    tb = LoggedToolBox(store, period.start, period.end); submit = SubmitReportTool()
    agent = build_agent(tb, CrashingLlm(crash_on_call=crash_after), submit)
    app = App(name="sherlog", root_agent=agent, resumability_config=ResumabilityConfig(is_resumable=True))
    return Runner(app=app, session_service=SqliteSessionService(str(DB))), period, submit

SID = "sherlog-2020-07-18T10:00"   # deterministic per period => idempotency key

async def go(mode):
    r, period, submit = make(2 if mode == "crash" else 0)
    svc = r.session_service
    sess = await svc.get_session(app_name="sherlog", user_id="u", session_id=SID)
    msg, inv = None, None
    if sess is None:
        await svc.create_session(app_name="sherlog", user_id="u", session_id=SID)
        msg = types.Content(role="user", parts=[types.Part(text=USER_TEMPLATE.format(start=period.start, end=period.end))])
    else:
        inv = sess.events[-1].invocation_id
        done = any(p.function_response and p.function_response.name == "submit_report" for e in sess.events for p in (e.content.parts if e.content else []))
        print(f"[pid {os.getpid()}] session exists with {len(sess.events)} events; submit_report already answered: {done}; resuming invocation {inv}")
        if done: print("  -> idempotent: nothing to do"); return
    async for ev in r.run_async(user_id="u", session_id=SID, new_message=msg, invocation_id=inv, run_config=RunConfig(max_llm_calls=20)):
        for p in (ev.content.parts if ev.content else []):
            if p.function_call: print(f"[pid {os.getpid()}] call {p.function_call.name}")
    print(f"[pid {os.getpid()}] finished; report verdict={submit.report.verdict.value if submit.report else None}")
    print("tool executions (pid name):", [l.strip() for l in TOOLLOG.open()])

if __name__ == "__main__":
    if sys.argv[1] == "crash": DB.unlink(missing_ok=True); TOOLLOG.unlink(missing_ok=True)
    asyncio.run(go(sys.argv[1]))
