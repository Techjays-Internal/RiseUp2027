"""Tracing and the command-line runner, using the scripted fake LLM."""
import json

from langchain_core.messages import AIMessage
from langgraph.types import Command

from app import cli
from app.agent.graph import build_agent
from app.agent.trace import format_trace, traced_invoke
from tests.test_agent import ScriptedLLM, login, start


def test_trace_records_model_and_tool_steps_and_pause(app_db, tmp_path, monkeypatch):
    monkeypatch.setattr("app.agent.trace.TRACE_DIR", tmp_path)
    agent, cfg = start(login("priya"), [
        ("get_my_team", {}),
        ("assign_courses", {"employee": "Arjun", "course_names_or_codes": ["SQL101"]}),
        "Done.",
    ])
    out, t = traced_invoke(agent, {"messages": [("user", "assign SQL to Arjun")]}, cfg, "priya", "assign SQL to Arjun")
    kinds = [(s["type"], s.get("name")) for s in t["steps"]]
    assert kinds == [("model_call", None), ("tool_call", "get_my_team"),
                     ("model_call", None), ("tool_call", "assign_courses")]
    assert t["steps"][0]["tool_calls"][0]["name"] == "get_my_team"
    assert "Arjun Mehta" in t["steps"][1]["result"]
    assert t["steps"][3]["result"].startswith("PAUSED") and not t["steps"][3]["error"]
    assert t["outcome"] == "paused_for_confirmation"
    assert t["totals"]["model_calls"] == 2 and t["totals"]["tool_calls"] == 2
    saved = json.loads(open(t["file"], encoding="utf-8").read())
    assert saved["run_id"] == t["run_id"]

    out, t2 = traced_invoke(agent, Command(resume={"approved": True, "selected": ["SQL101"]}), cfg, "priya", "[resume]")
    assert t2["outcome"] == "answered" and '"ASSIGNED"' in t2["steps"][0]["result"]
    assert "TOTAL" in format_trace(t2)


def test_trace_counts_tokens_and_cost():
    from app.agent.trace import TraceRecorder
    from langchain_core.outputs import ChatGeneration, LLMResult
    import uuid
    rec = TraceRecorder("x", "hi", model="claude-sonnet-5-5")
    rid = uuid.uuid4()
    rec.on_chat_model_start({}, [[]], run_id=rid)
    msg = AIMessage(content="hello", usage_metadata={"input_tokens": 1000, "output_tokens": 200, "total_tokens": 1200})
    rec.on_llm_end(LLMResult(generations=[[ChatGeneration(message=msg)]]), run_id=rid)
    t = rec.finish("answered")
    assert t["totals"]["input_tokens"] == 1000 and t["totals"]["output_tokens"] == 200
    assert t["totals"]["cost_usd"] == round((1000 * 2 + 200 * 10) / 1_000_000, 6)


def _fake_agent(script):
    return lambda user: build_agent(user, llm=ScriptedLLM(script=script))


def test_cli_one_shot_with_auto_confirm(app_db, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("app.agent.trace.TRACE_DIR", tmp_path)
    monkeypatch.setattr(cli, "build_agent", _fake_agent([
        ("update_employee", {"employee": "Meera", "designation": "Senior DevOps Engineer"}),
        "Updated.",
    ]))
    assert cli.main(["--user", "hr.admin", "--confirm", "yes", "promote Meera to Senior DevOps Engineer"]) == 0
    out = capsys.readouterr().out
    assert "CONFIRMATION NEEDED" in out and "approved" in out and "Updated." in out
    assert "TOOL" in out and "update_employee" in out
    assert len(list(tmp_path.glob("*.json"))) == 2  # the question + the resume


def test_cli_bad_login(app_db, capsys):
    assert cli.main(["--user", "priya", "--password", "nope", "hi"]) == 1
    assert "Login failed" in capsys.readouterr().out
