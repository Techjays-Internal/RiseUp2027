"""F4: context compaction mid-run (token_threshold) + stable system prompt + capped tool output. Run: ../.venv/bin/python f4_compaction.py"""
import asyncio, hashlib, json, pathlib, sys, uuid
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from google.adk.agents.run_config import RunConfig
from google.adk.apps import App
from google.adk.apps.app import EventsCompactionConfig
from google.adk.apps.llm_event_summarizer import LlmEventSummarizer
from google.adk.models import LlmResponse
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import types
from adk_sherlog import ScriptedLlm, SherlogTool, SubmitReportTool, build_agent
from agent.schemas import Period
from agent.store import LogStore, parse_time
from agent.tools import ToolBox

CASE = pathlib.Path("/Users/amal/Projects/sherlog/evals/cases/dev/03_sqli_single_a")
WINDOW = 4000; THRESH = int(0.6 * WINDOW)        # "compact past 60% of the model window" = 2400 tokens (toy window)
log = []

class Fake(ScriptedLlm):
    async def generate_content_async(self, req, stream=False):
        sysi = req.config.system_instruction if req.config else None
        has_tools = bool(req.config and req.config.tools)
        text = json.dumps([c.model_dump(mode="json", exclude_none=True) for c in req.contents], default=str)
        ptok = (len(text) + len(str(sysi))) // 4
        if not has_tools:   # the summariser call
            log.append(("SUMMARY-CALL", len(req.contents), ptok, ""))
            yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text="Summary: log_stats and several query_logs pages read; IP 1.2.3.4 suspicious.")]))
            return
        n = sum(1 for r in log if r[0] == 'MODEL')
        log.append(("MODEL", len(req.contents), ptok, hashlib.md5(str(sysi).encode()).hexdigest()[:8]))
        fc = (types.FunctionCall(id=f"q{n}", name="query_logs", args={"limit": 50, "offset": 50 * n}) if n < 8 else
              types.FunctionCall(id="s", name="submit_report", args={"verdict": "unclear", "summary": "done"}))
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(function_call=fc)]),
                          usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=ptok, candidates_token_count=20, total_token_count=ptok + 20))

async def main():
    key = json.loads((CASE / "answer.json").read_text()); store = LogStore.from_parquet(CASE / "window.parquet")
    period = Period(start=parse_time(key["period"]["start"]), end=parse_time(key["period"]["end"]))
    tb = ToolBox(store, period.start, period.end); submit = SubmitReportTool()
    m = Fake()
    agent = build_agent(tb, m, submit)
    app = App(name="sherlog", root_agent=agent, events_compaction_config=EventsCompactionConfig(
        summarizer=LlmEventSummarizer(llm=Fake()), token_threshold=THRESH, event_retention_size=4))
    r = Runner(app=app, session_service=InMemorySessionService(), auto_create_session=True)
    sid = uuid.uuid4().hex
    async for ev in r.run_async(user_id="u", session_id=sid, new_message=types.Content(role="user", parts=[types.Part(text="go")]), run_config=RunConfig(max_llm_calls=30)):
        if ev.actions and ev.actions.compaction: print("  >> compaction event emitted")
    print(f"threshold={THRESH} tokens; per model call: (kind, #contents, est prompt tokens, system-prompt hash)")
    for row in log: print("  ", row)
    print("submitted:", submit.report is not None)
asyncio.run(main())
