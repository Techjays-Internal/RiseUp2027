import json
from pathlib import Path

import pytest

from discovery import tools as T
from discovery.config import Settings
from discovery.documents import load_bundle
from discovery.llm import ChatResult, FakeLLM
from discovery.raw_loop import run_research
from discovery.schemas import Brief, UnknownItem
from discovery.trace import Tracer

BUNDLE = load_bundle(Path(__file__).parent / "fixtures" / "bundle_basic")
BRIEF = Brief(bundle="b", unknown=[UnknownItem(id="U1", kind="gap", text="What does agentic merchant mean?")])


def tool_call(name, args, i=1):
    return ChatResult(tool_calls=[{"id": f"c{i}", "name": name, "arguments": json.dumps(args)}])


def final(findings):
    return ChatResult(content=json.dumps({"findings": findings}))


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "_search_ddgs", lambda query, max_results: [
        {"title": "Agentic commerce", "href": "https://x.example/a", "body": "agents buy for shoppers"}])
    tracer = Tracer(tmp_path / "r", {})
    return T.build_tools(BUNDLE, Settings()), tracer


def test_calls_tool_then_returns_findings(env):
    tools, tracer = env
    llm = FakeLLM([tool_call("web_search", {"query": "agentic commerce"}),
                   final([{"text": "Agents can buy on behalf of shoppers", "url": "https://x.example/a"}])])
    findings, notes = run_research(BRIEF, BUNDLE, llm, tools, tracer, max_steps=5)
    assert len(findings) == 1 and findings[0].url == "https://x.example/a" and findings[0].id == "L1"
    assert len(llm.calls) == 2 and sum(e["kind"] == "tool" for e in tracer.events) == 1
    # the tool result was fed back to the model with its call id
    assert any(m.get("role") == "tool" and m.get("tool_call_id") == "c1" for m in llm.calls[1]["messages"])


def test_stops_at_max_steps(env):
    tools, tracer = env
    llm = FakeLLM([tool_call("web_search", {"query": f"q{i}"}, i) for i in range(3)] + [final([])])
    findings, notes = run_research(BRIEF, BUNDLE, llm, tools, tracer, max_steps=3)
    assert "stopped: max_steps" in notes
    assert sum(1 for c in llm.calls if c["tools"]) == 3


def test_search_errors_still_finish(env, monkeypatch):
    tools, tracer = env
    monkeypatch.setattr(T, "_search_ddgs", lambda query, max_results: (_ for _ in ()).throw(RuntimeError("down")))
    llm = FakeLLM([tool_call("web_search", {"query": "x"}), final([])])
    findings, notes = run_research(BRIEF, BUNDLE, llm, tools, tracer, max_steps=5)
    assert findings == [] and "research unavailable" in notes


def test_findings_without_url_dropped(env):
    tools, tracer = env
    llm = FakeLLM([final([{"text": "no source", "url": ""}, {"text": "ok", "url": "https://y.example"}])])
    findings, _ = run_research(BRIEF, BUNDLE, llm, tools, tracer, max_steps=5)
    assert [f.text for f in findings] == ["ok"]


def test_non_json_final_gets_one_followup(env):
    tools, tracer = env
    llm = FakeLLM([ChatResult(content="Here is what I found..."), final([{"text": "t", "url": "https://z.example"}])])
    findings, _ = run_research(BRIEF, BUNDLE, llm, tools, tracer, max_steps=5)
    assert len(findings) == 1 and llm.calls[1]["tools"] is None and llm.calls[1]["json_mode"] is True
