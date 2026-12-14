"""Family Q&A: the model chooses tools. A scripted fake model stands in for SubAPI."""

import json

from langgraph.checkpoint.memory import MemorySaver

from sukhamano import graph, llm, raw_loop, tools

STATE = {
    "history": [
        {"day": 3, "dose": "unknown", "symptoms": ["dizziness"]},
        {"day": 4, "dose": "missed", "symptoms": ["dizziness"]},
        {"day": 5, "dose": "unknown", "symptoms": ["dizziness"]},
    ],
    "alerted": ["dizziness"],
    "doctor_suggested": True,
}


def call(name, args, cid="c1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


class FakeModel:
    """Asks for get_day(Thu), then answers from the tool result it was given."""

    def __init__(self):
        self.seen = []

    def __call__(self, messages, tools=None, purpose="", **_):
        self.seen.append([m["role"] for m in messages])
        if messages[-1]["role"] == "tool":
            thu = json.loads(messages[-1]["content"])
            return {"content": f"On Thursday the medicine was {thu['medicine']}."}
        assert tools and {t["function"]["name"] for t in tools} == {"get_week_history", "get_day", "get_alerts"}
        return {"content": "", "tool_calls": [call("get_day", {"day": "Thu"})]}


def test_tools_validate_and_answer():
    assert json.loads(tools.run("get_day", '{"day": "Thu"}', STATE, 5)) == \
        {"day": "Thu", "medicine": "missed", "symptoms": ["dizziness"], "untrusted": True}
    assert json.loads(tools.run("get_day", {"day": "yesterday"}, STATE, 5))["day"] == "Thu"
    assert json.loads(tools.run("get_day", {"day": "Mon"}, STATE, 5))["note"] == "no check-in recorded"
    assert len(json.loads(tools.run("get_week_history", {"days": 2}, STATE, 5))["days"]) == 2
    assert json.loads(tools.run("get_alerts", {}, STATE, 5)) == \
        {"alerted_about": ["dizziness"], "urgent_alerts": [], "doctor_suggested": True, "untrusted": True}
    assert "invalid arguments" in tools.run("get_day", {"day": "someday"}, STATE, 5)
    assert "invalid arguments" in tools.run("get_week_history", "not json", STATE, 5)
    assert "unknown tool" in tools.run("delete_records", {}, STATE, 5)


def test_raw_loop_calls_tool_then_answers():
    model = FakeModel()
    answer, steps = raw_loop.answer("Did she take it on Thursday?", STATE, today=5, chat=model)
    assert answer == "On Thursday the medicine was missed."
    assert steps == 2
    assert model.seen[1] == ["system", "user", "assistant", "tool"]


def test_raw_loop_stops_at_max_steps():
    def always_tools(messages, **_):
        return {"content": "", "tool_calls": [call("get_week_history", {"days": len(messages)})]}

    answer, steps = raw_loop.answer("?", STATE, today=5, chat=always_tools)
    assert steps == raw_loop.MAX_STEPS and answer.startswith("Sorry")


def _graph_with_week(monkeypatch, model):
    monkeypatch.setattr(llm, "chat", model)
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "qa"}}
    agent.update_state(cfg, STATE, as_node="act")
    return agent, cfg


def test_graph_tool_loop_answers_family(monkeypatch):
    sent = []
    monkeypatch.setattr(graph.whatsapp, "send", lambda to, text, buttons=None: sent.append(text))
    agent, cfg = _graph_with_week(monkeypatch, FakeModel())
    out = agent.invoke({"event": {"kind": "family_question", "text": "Thursday?", "day": 5}}, cfg)
    assert out["decision"] == "family_answer" and out["reason"] == "2 model call(s)"
    assert sent == ["💬 On Thursday the medicine was missed."]
    assert [m["role"] for m in out["qa_messages"]] == ["system", "user", "assistant", "tool", "assistant"]


def test_graph_tool_loop_is_capped(monkeypatch):
    calls = []

    def always_tools(messages, **_):
        calls.append(1)
        return {"content": "", "tool_calls": [call("get_week_history", {"days": len(messages)})]}

    monkeypatch.setattr(graph.whatsapp, "send", lambda *a, **k: None)
    agent, cfg = _graph_with_week(monkeypatch, always_tools)
    out = agent.invoke({"event": {"kind": "family_question", "text": "?", "day": 5}}, cfg)
    assert len(calls) == graph.MAX_QA_STEPS
    assert out["sent"][0]["text"].startswith("💬 Sorry")


def test_llm_chat_reports_tokens(monkeypatch, tmp_path):
    class R:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"choices": [{"message": {"content": "hi"}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 3}}

    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    trace_file = tmp_path / "t.jsonl"
    monkeypatch.setenv("SUKHAMANO_TRACE_FILE", str(trace_file))
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: R())
    assert llm.chat([{"role": "user", "content": "x"}], purpose="probe")["content"] == "hi"
    line = json.loads(trace_file.read_text().splitlines()[-1])
    assert line["step"] == "llm" and line["prompt_tokens"] == 12 and line["completion_tokens"] == 3
    assert line["reply"] == "hi"


class FakeProc:
    def __init__(self, out, code=0):
        self.stdout, self.returncode, self.stderr = json.dumps(out), code, ""


def test_claude_cli_backend_emulates_tool_calls(monkeypatch):
    monkeypatch.setenv("SUKHAMANO_CLAUDE_CLI", "auto")
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    seen = {}

    def run(args, **kw):
        seen["args"] = args
        return FakeProc({"type": "result", "is_error": False,
                         "structured_output": {"tool_calls": [{"name": "get_day", "arguments": {"day": "Thu"}}],
                                               "answer": ""},
                         "usage": {"input_tokens": 5, "cache_creation_input_tokens": 100, "output_tokens": 20}})

    monkeypatch.setattr(llm.subprocess, "run", run)
    msg = llm.chat([{"role": "system", "content": "S"}, {"role": "user", "content": "Thu?"}],
                   tools=tools.SPECS, purpose="t")
    assert msg["tool_calls"][0]["function"] == {"name": "get_day", "arguments": '{"day": "Thu"}'}
    assert "--tools" in seen["args"] and "--json-schema" in seen["args"]
    assert "get_week_history" in seen["args"][seen["args"].index("--system-prompt") + 1]
    assert seen["args"][-1] == "USER: Thu?"


def test_claude_cli_backend_final_answer_and_transcript(monkeypatch):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    seen = {}

    def run(args, **kw):
        seen["prompt"] = args[-1]
        return FakeProc({"is_error": False, "structured_output": {"tool_calls": [], "answer": "Missed on Thu."},
                         "usage": {"input_tokens": 1, "output_tokens": 2}})

    monkeypatch.setattr(llm.subprocess, "run", run)
    history = [{"role": "system", "content": "S"}, {"role": "user", "content": "Thu?"},
               {"role": "assistant", "content": "", "tool_calls": [call("get_day", {"day": "Thu"})]},
               {"role": "tool", "tool_call_id": "c1", "content": '{"medicine": "missed"}'}]
    assert llm.chat(history, tools=tools.SPECS) == {"content": "Missed on Thu.", "stop_reason": "end_turn",
                                                      "calls": 1, "cost_usd": 2.2e-05}  # 1 in + 2 out at Sonnet prices
    assert 'YOU CALLED TOOLS: [{"name": "get_day"' in seen["prompt"]
    assert 'TOOL RESULT: {"medicine": "missed"}' in seen["prompt"]


def test_claude_cli_structured_output_and_errors(monkeypatch):
    import pytest

    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc(
        {"is_error": False, "structured_output": {"dose": "taken", "symptoms": []}, "usage": {}}))
    out = llm.chat([{"role": "user", "content": "x"}],
                   response_format={"type": "json_schema", "json_schema": {"schema": {"type": "object"}}})
    assert json.loads(out["content"]) == {"dose": "taken", "symptoms": []}
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc({"is_error": True, "result": "limit"}, 1))
    with pytest.raises(RuntimeError, match="limit"):
        llm.chat([{"role": "user", "content": "x"}])


def test_subapi_down_falls_back_to_claude_cli(monkeypatch):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")

    def down(*a, **k):
        raise llm.httpx.ConnectError("refused")

    monkeypatch.setattr(llm.httpx, "post", down)
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc(
        {"is_error": False, "structured_output": {"tool_calls": [], "answer": "ok"}, "usage": {}}))
    assert llm.chat([{"role": "user", "content": "x"}], tools=tools.SPECS)["content"] == "ok"
    assert llm.backend() == "subapi" and llm.available()


def test_no_backend_at_all(monkeypatch):
    import pytest

    assert llm.backend() == "none" and not llm.available()
    with pytest.raises(RuntimeError, match="no model backend"):
        llm.chat([{"role": "user", "content": "x"}])


def test_claude_cli_retries_when_it_claims_a_tool_failed(monkeypatch):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    replies = [
        {"is_error": False, "structured_output": {"tool_calls": [], "answer":
            "I can't tell you right now. The alerts lookup failed with a tool not available error."}, "usage": {}},
        {"is_error": False, "structured_output": {"tool_calls": [{"name": "get_alerts", "arguments": {}}],
                                                  "answer": ""}, "usage": {}},
    ]
    prompts = []

    def run(args, **kw):
        prompts.append(args[args.index("--system-prompt") + 1])
        return FakeProc(replies.pop(0))

    monkeypatch.setattr(llm.subprocess, "run", run)
    msg = llm.chat([{"role": "user", "content": "alerts?"}], tools=tools.SPECS)
    assert msg["tool_calls"][0]["function"]["name"] == "get_alerts"
    assert len(prompts) == 2 and "do not say a tool failed" in prompts[1]


def test_claude_cli_does_not_retry_an_answer_after_tool_results(monkeypatch):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    calls = []
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: calls.append(1) or FakeProc(
        {"is_error": False, "structured_output": {"tool_calls": [], "answer": "No check-in was recorded on Monday."},
         "usage": {}}))
    history = [{"role": "user", "content": "Monday?"},
               {"role": "assistant", "content": "", "tool_calls": [call("get_day", {"day": "Mon"})]},
               {"role": "tool", "tool_call_id": "c1", "content": '{"note": "no check-in recorded"}'}]
    assert llm.chat(history, tools=tools.SPECS)["content"].startswith("No check-in")
    assert len(calls) == 1


def test_claude_cli_retries_a_first_reply_without_tools(monkeypatch):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    replies = [
        {"is_error": False, "structured_output": {"tool_calls": [], "answer":
            "I can't check right now. The lookup tools for Amma's records aren't working."}, "usage": {}},
        {"is_error": False, "structured_output": {"tool_calls": [{"name": "get_day", "arguments": {"day": "Thu"}}],
                                                  "answer": ""}, "usage": {}},
    ]
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc(replies.pop(0)))
    msg = llm.chat([{"role": "user", "content": "Thursday?"}], tools=tools.SPECS)
    assert msg["tool_calls"][0]["function"]["name"] == "get_day" and replies == []
