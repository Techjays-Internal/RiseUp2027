import json
from datetime import date

import httpx2 as httpx
import openai
import pytest

from standup_copilot.data.agents.research_engine import ELIDED, NUDGE, RawResearchEngine
from standup_copilot.data.repositories.in_memory_meeting_archive import InMemoryMeetingArchive
from standup_copilot.domain.repositories.research_engine import ResearchRequest
from standup_copilot.domain.usecases.report_validator import (
    SUBMIT_REPORT_TOOL_NAME,
    ReportValidator,
)
from standup_copilot.domain.usecases.research_tools import (
    ListMeetingsTool,
    ReadMeetingTool,
    SearchMeetingsTool,
)
from standup_copilot.domain.usecases.toolbox import Toolbox
from tests.contracts.meeting_archive_contract import T1, T2, record
from tests.fakes import RecordingTracer, ScriptedLLM, fake_response, fake_tool_call

M1 = "acme-standup/2026-11-02"
TODAY = date(2026, 12, 5)
GOOD = {"answer": "Stripe keys.", "findings": [{"claim": "Omar blocked", "citations": [
    {"meeting_id": M1, "line": 2, "quote": "blocked on the Stripe sandbox keys"}]}]}
BAD = {"answer": "x", "findings": [{"claim": "c", "citations": [
    {"meeting_id": M1, "line": 2, "quote": "invented words"}]}]}


def call(name, args, n=0):
    return fake_response(tool_calls=[fake_tool_call(f"c{n}", name, args)])


@pytest.fixture
def world():
    archive = InMemoryMeetingArchive()
    archive.add(record(2, T1))
    archive.add(record(9, T2))
    toolbox = Toolbox([ListMeetingsTool(archive), SearchMeetingsTool(archive),
                       ReadMeetingTool(archive)])
    return toolbox, ReportValidator(archive)


def run(world, script, max_steps=8, **kw):
    llm = ScriptedLLM(script)
    tracer = RecordingTracer()
    engine = RawResearchEngine(llm, "m", **kw)
    out = engine.run(ResearchRequest("Why is payments late?", TODAY, max_steps), *world, tracer)
    return out, llm, tracer


def test_investigates_then_submits(world):
    out, llm, _ = run(world, [call("search_meetings", {"query": "stripe"}, 0),
                              call(SUBMIT_REPORT_TOOL_NAME, GOOD, 1)])
    assert out.error is None and out.steps == 2
    assert out.report.question == "Why is payments late?"
    tool_msg = llm.requests[1]["messages"][-1]
    assert tool_msg["role"] == "tool" and "Stripe" in tool_msg["content"]
    assert "Today is 2026-12-05" in llm.requests[0]["messages"][0]["content"]
    assert any(t["function"]["name"] == SUBMIT_REPORT_TOOL_NAME for t in llm.requests[0]["tools"])


def test_invented_quote_is_sent_back_then_fixed(world):
    out, llm, _ = run(world, [call(SUBMIT_REPORT_TOOL_NAME, BAD, 0),
                              call(SUBMIT_REPORT_TOOL_NAME, GOOD, 1)])
    assert out.report is not None and out.steps == 2
    assert "quote not found" in llm.requests[1]["messages"][-1]["content"]


def test_gives_up_after_repeated_invalid_reports(world):
    out, _, _ = run(world, [call(SUBMIT_REPORT_TOOL_NAME, BAD, i) for i in range(3)])
    assert out.report is None and out.error.startswith("report validation failed")


def test_repeat_call_is_refused_not_run(world):
    out, llm, tracer = run(world, [call("search_meetings", {"query": "stripe"}, 0),
                                   call("search_meetings", {"query": "stripe"}, 1),
                                   call(SUBMIT_REPORT_TOOL_NAME, GOOD, 2)])
    assert "repeated call" in llm.requests[2]["messages"][-1]["content"]
    assert out.report is not None


def test_no_action_gets_nudge(world):
    out, llm, _ = run(world, [fake_response(content="thinking..."),
                              call(SUBMIT_REPORT_TOOL_NAME, GOOD, 1)])
    assert llm.requests[1]["messages"][-1] == {"role": "user", "content": NUDGE}
    assert out.report is not None


def test_budget_warning_and_max_steps(world):
    script = [call("search_meetings", {"query": f"q{i}"}, i) for i in range(3)]
    out, llm, _ = run(world, script, max_steps=3)
    assert out.error == "max_steps reached" and out.report is None
    warned = [m for m in llm.requests[2]["messages"] if "Step budget" in str(m.get("content"))]
    assert warned


def test_model_outage_is_reported_not_raised(world):
    err = openai.APIConnectionError(request=httpx.Request("POST", "http://x"))
    out, _, _ = run(world, [err])
    assert out.error.startswith("model unavailable") and out.steps == 1


def test_context_compaction_elides_oldest_results(world):
    script = [call("read_meeting", {"meeting_id": M1, "start": i}, i) for i in range(1, 4)]
    script.append(call(SUBMIT_REPORT_TOOL_NAME, GOOD, 9))
    out, llm, tracer = run(world, script, max_context_chars=1500)
    last = llm.requests[-1]["messages"]
    assert any(m.get("content") == ELIDED for m in last)
    assert last[-1]["content"] != ELIDED  # newest result kept
    assert any(e["name"] == "context_compaction" for e in tracer.entries)
    assert out.report is not None


def test_text_mode_parses_json_actions(world):
    body = json.dumps({"tool": SUBMIT_REPORT_TOOL_NAME, "args": GOOD})
    out, llm, _ = run(world, [fake_response(content=f"```json\n{body}\n```")],
                      tool_mode="text")
    assert out.report is not None
    assert "tools" not in llm.requests[0]
    assert "search_meetings" in llm.requests[0]["messages"][0]["content"]


def test_stops_cleanly_at_the_cost_cap(world):
    from standup_copilot.domain.entities.pricing import Pricing
    llm = ScriptedLLM([call("search_meetings", {"query": f"q{i}"}, i) for i in range(5)])
    tracer = RecordingTracer(Pricing(in_per_mtok=100_000, out_per_mtok=0))
    out = RawResearchEngine(llm, "m", max_cost_usd=1.0).run(
        ResearchRequest("Why?", TODAY, 8), *world, tracer)
    assert out.error.startswith("cost budget reached") and out.report is None
    assert len(llm.requests) == 1
