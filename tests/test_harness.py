"""The loop rules: only end_turn is an answer, tool errors go back to the model, retries on rate limits."""

import json

import httpx
import pytest
from langgraph.checkpoint.memory import MemorySaver

from sukhamano import extract, graph, llm, raw_loop, tools

STATE = {"history": [{"day": 4, "dose": "missed", "symptoms": ["dizziness"]}], "alerted": [], "doctor_suggested": False}
STOPPED = "Sorry, I couldn't answer that just now."


def call(name, args, cid="c1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def trace_lines(tmp_path):
    return [json.loads(line) for line in (tmp_path / "trace.jsonl").read_text().splitlines()]


@pytest.fixture
def sleeps(monkeypatch):
    waited = []
    monkeypatch.setattr(llm, "sleep", waited.append)
    return waited


# ---- stop reasons: SubAPI ------------------------------------------------------------

def response(status=200, finish="stop", content="hi", tool_calls=None, headers=None):
    message = {"content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    choice = {"message": message}
    if finish is not None:
        choice["finish_reason"] = finish
    return httpx.Response(status, headers=headers, json={"choices": [choice]},
                          request=httpx.Request("POST", "http://gw/v1/chat/completions"))


@pytest.mark.parametrize("finish, calls, expected", [
    ("stop", None, "end_turn"),
    ("tool_calls", [call("get_alerts", {})], "tool_use"),
    ("stop", [call("get_alerts", {})], "tool_use"),  # some gateways say "stop" with tool calls
    ("length", None, "max_tokens"),
    ("content_filter", None, "refusal"),
    ("something_new", None, "error"),
    (None, None, "end_turn"),  # no finish_reason at all: judged by the tool calls
])
def test_subapi_stop_reason_is_normalized_and_traced(monkeypatch, tmp_path, finish, calls, expected):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: response(finish=finish, tool_calls=calls))
    assert llm.chat([{"role": "user", "content": "x"}])["stop_reason"] == expected
    assert trace_lines(tmp_path)[-1]["stop_reason"] == expected


# ---- stop reasons: the claude command ------------------------------------------------

class FakeProc:
    def __init__(self, out, code=0):
        self.stdout, self.returncode, self.stderr = json.dumps(out), code, ""


@pytest.mark.parametrize("out, expected", [
    ({"subtype": "success", "structured_output": {"tool_calls": [], "answer": "ok"}}, "end_turn"),
    ({"subtype": "success", "structured_output": {"tool_calls": [{"name": "get_alerts", "arguments": {}}],
                                                  "answer": ""}}, "tool_use"),
    ({"subtype": "success", "stop_reason": "max_tokens", "result": '{"tool_calls": [], "ans'}, "max_tokens"),
    ({"subtype": "success", "stop_reason": "refusal", "result": "I can't help with that."}, "refusal"),
    ({"subtype": "error_max_turns", "result": ""}, "error"),
])
def test_claude_cli_stop_reason(monkeypatch, tmp_path, out, expected):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc({"is_error": False, "usage": {}, **out}))
    history = [{"role": "user", "content": "x"},  # after a tool result, so the D-059 retry stays out of it
               {"role": "assistant", "content": "", "tool_calls": [call("get_alerts", {})]},
               {"role": "tool", "tool_call_id": "c1", "content": "{}"}]
    assert llm.chat(history, tools=tools.SPECS)["stop_reason"] == expected
    assert trace_lines(tmp_path)[-1]["stop_reason"] == expected


def test_claude_cli_plain_reply_is_end_turn(monkeypatch):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: FakeProc({"is_error": False, "result": "hi"}))
    assert llm.chat([{"role": "user", "content": "x"}]) == {"content": "hi", "stop_reason": "end_turn",
                                                             "calls": 1, "cost_usd": 0.0}


def test_stop_reason_of_a_message():
    assert llm.stop_reason({"content": "hi"}) == "end_turn"
    assert llm.stop_reason({"content": "", "tool_calls": [call("get_alerts", {})]}) == "tool_use"
    assert llm.stop_reason({"content": "", "stop_reason": "tool_use"}) == "error"  # nothing to run
    assert llm.stop_reason({"content": "half a sen", "stop_reason": "max_tokens"}) == "max_tokens"


def test_extract_does_not_trust_a_cut_off_reply(monkeypatch, caplog):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: response(finish="length", content='{"dose": "tak'))
    assert extract.extract("text", "I feel dizzy")["symptoms"] == ["dizziness"]
    assert "using keywords" in caplog.text


# ---- the loops: only end_turn is an answer --------------------------------------------

def stops_with(reason, content="half an answer"):
    return lambda messages, **_: {"content": content, "stop_reason": reason}


def fails(messages, **_):
    raise RuntimeError("claude failed: boom")


@pytest.mark.parametrize("model, why", [
    (stops_with("max_tokens"), "max_tokens"),
    (stops_with("refusal"), "refusal"),
    (stops_with("error"), "error"),
    (stops_with("end_turn", content=""), "empty answer"),
    (fails, "error (RuntimeError)"),
])
def test_raw_loop_reports_a_stopped_run(tmp_path, model, why):
    answer, steps = raw_loop.answer("?", STATE, today=5, chat=model)
    assert answer.startswith(STOPPED) and steps == 1
    stopped = [line for line in trace_lines(tmp_path) if line["name"] == "raw_stopped"]
    assert stopped == [{**stopped[0], "decision": "family_answer_stopped", "reason": f"{why} after 1 model call(s)"}]


def test_raw_loop_turn_limit_is_a_stopped_run(tmp_path):
    answer, steps = raw_loop.answer("?", STATE, today=5, chat=lambda m, **_: {  # new arguments each time
        "content": "", "tool_calls": [call("get_week_history", {"days": len(m)})], "stop_reason": "tool_use"})
    assert answer.startswith(STOPPED) and steps == raw_loop.MAX_STEPS
    assert trace_lines(tmp_path)[-1]["reason"] == f"max_turns after {raw_loop.MAX_STEPS} model call(s)"


def graph_run(monkeypatch, model):
    sent = []
    monkeypatch.setattr(llm, "chat", model)
    monkeypatch.setattr(graph.whatsapp, "send", lambda to, text, buttons=None: sent.append(text))
    agent = graph.build(checkpointer=MemorySaver())
    cfg = {"configurable": {"thread_id": "qa"}}
    agent.update_state(cfg, STATE, as_node="act")
    return agent.invoke({"event": {"kind": "family_question", "text": "Thursday?", "day": 5}}, cfg), sent


@pytest.mark.parametrize("model, why", [
    (stops_with("max_tokens"), "max_tokens"),
    (stops_with("refusal"), "refusal"),
    (fails, "error (RuntimeError)"),
])
def test_graph_reports_a_stopped_run(monkeypatch, tmp_path, model, why):
    out, sent = graph_run(monkeypatch, model)
    assert out["decision"] == "family_answer_stopped" and out["reason"] == f"{why} after 1 model call(s)"
    assert sent[0].startswith(f"💬 {STOPPED}") and "half an answer" not in sent[0]
    node = [line for line in trace_lines(tmp_path) if line["name"] == "qa_reply"][-1]
    assert node["decision"] == "family_answer_stopped"


def test_graph_turn_limit_is_a_stopped_run(monkeypatch):
    out, sent = graph_run(monkeypatch, lambda m, **_: {"content": "", "tool_calls": [
        call("get_week_history", {"days": len(m)})]})  # new arguments each time, so not a loop
    assert out["decision"] == "family_answer_stopped"
    assert out["reason"] == f"max_turns after {graph.MAX_QA_STEPS} model call(s)"


def test_graph_tool_calls_cut_off_are_not_run(monkeypatch):
    """A max_tokens reply with (possibly truncated) tool calls stops; the tools are not run."""
    out, _ = graph_run(monkeypatch, lambda m, **_: {
        "content": "", "tool_calls": [call("get_alerts", {})], "stop_reason": "max_tokens"})
    assert out["decision"] == "family_answer_stopped" and out["reason"].startswith("max_tokens")
    assert [m["role"] for m in out["qa_messages"]] == ["system", "user", "assistant"]


# ---- tool errors go back to the model --------------------------------------------------

def test_tool_failures_are_marked_is_error(tmp_path):
    for name, args in [("delete_records", {}), ("get_day", {"day": "someday"}), ("get_week_history", "not json")]:
        result = json.loads(tools.run(name, args, STATE, 5))
        assert result["is_error"] is True and result["error"]
    broken = {"history": [{"day": 5}]}  # a record without a dose: the tool itself raises
    assert json.loads(tools.run("get_day", {"day": "today"}, broken, 5)) == {
        "error": "get_day: the elder's record is damaged (dose missing in 1 of 1 day(s), symptoms missing in 1 of "
                 "1 day(s))", "hint": tools.NO_RETRY, "is_error": True}
    assert "is_error" not in json.loads(tools.run("get_alerts", {}, STATE, 5))
    spans = [line for line in trace_lines(tmp_path) if line["step"] == "tool"]
    assert [s["is_error"] for s in spans] == [True, True, True, True, False]


class RecoversFromToolError:
    """Calls a tool that does not exist, then sees the error and uses a real one, then answers."""

    def __init__(self):
        self.errors_seen = []

    def __call__(self, messages, **_):
        if messages[-1]["role"] != "tool":
            return {"content": "", "tool_calls": [call("get_everything", {})], "stop_reason": "tool_use"}
        result = json.loads(messages[-1]["content"])
        self.errors_seen.append(result.get("is_error", False))
        if result.get("is_error"):
            return {"content": "", "tool_calls": [call("get_day", {"day": "yesterday"}, "c2")], "stop_reason": "tool_use"}
        return {"content": f"Yesterday the medicine was {result['medicine']}.", "stop_reason": "end_turn"}


def test_raw_loop_continues_after_a_tool_error():
    model = RecoversFromToolError()
    assert raw_loop.answer("Yesterday?", STATE, today=5, chat=model) == ("Yesterday the medicine was missed.", 3)
    assert model.errors_seen == [True, False]


def test_graph_continues_after_a_tool_error(monkeypatch):
    model = RecoversFromToolError()
    out, sent = graph_run(monkeypatch, model)
    assert out["decision"] == "family_answer" and sent == ["💬 Yesterday the medicine was missed."]
    assert model.errors_seen == [True, False]


# ---- retries: SubAPI rate limits and server errors -------------------------------------

def test_subapi_retries_429_honouring_retry_after(monkeypatch, tmp_path, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    replies = [response(429, headers={"Retry-After": "3"}), response(content="ok")]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: replies.pop(0))
    assert llm.chat([{"role": "user", "content": "x"}], purpose="p")["content"] == "ok"
    assert sleeps == [3.0]
    retry = [line for line in trace_lines(tmp_path) if line["step"] == "retry"]
    assert [(r["name"], r["attempt"], r["status"], r["wait_s"]) for r in retry] == [("p", 1, 429, 3.0)]


def test_subapi_gives_up_after_two_retries(monkeypatch, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    posts = []
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: posts.append(1) or response(503))
    with pytest.raises(httpx.HTTPStatusError):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(posts) == 3 and sleeps == [1.0, 2.0]  # backoff when there is no Retry-After


def test_subapi_retry_wait_is_capped_and_odd_headers_fall_back(monkeypatch, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    replies = [response(429, headers={"Retry-After": "600"}),
               response(502, headers={"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}), response(content="ok")]
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: replies.pop(0))
    assert llm.chat([{"role": "user", "content": "x"}])["content"] == "ok"
    assert sleeps == [llm.MAX_WAIT, 2.0]


def test_subapi_does_not_retry_a_client_error(monkeypatch, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    posts = []
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: posts.append(1) or response(400))
    with pytest.raises(httpx.HTTPStatusError):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(posts) == 1 and sleeps == []


# ---- retries: the claude command --------------------------------------------------------

LIMIT = FakeProc({"is_error": True, "result": "Claude AI usage limit reached|1765400000"}, 1)
OK = FakeProc({"is_error": False, "result": "ok"})


def test_claude_cli_retries_once_on_a_usage_limit(monkeypatch, tmp_path, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    replies = [LIMIT, OK]
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: replies.pop(0))
    assert llm.chat([{"role": "user", "content": "x"}], purpose="p")["content"] == "ok"
    assert sleeps == [llm.CLI_RETRY_WAIT]
    retry = [line for line in trace_lines(tmp_path) if line["step"] == "retry"]
    assert len(retry) == 1 and retry[0]["backend"] == "claude-cli" and "usage limit" in retry[0]["detail"]


def test_claude_cli_gives_up_after_three_attempts_with_backoff(monkeypatch, tmp_path, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    runs = []
    overloaded = FakeProc({"is_error": True, "result": "API Error: 529 Overloaded"}, 1)
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: runs.append(1) or overloaded)
    with pytest.raises(RuntimeError, match="Overloaded"):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(runs) == 3 and sleeps == [5.0, 10.0]  # doubling from CLI_RETRY_WAIT, capped at MAX_WAIT
    assert [r["attempt"] for r in trace_lines(tmp_path) if r["step"] == "retry"] == [1, 2]


def test_claude_cli_does_not_retry_other_failures(monkeypatch, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    runs = []
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: runs.append(1) or FakeProc(
        {"is_error": True, "result": "Invalid API key"}, 1))
    with pytest.raises(RuntimeError, match="Invalid API key"):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(runs) == 1 and sleeps == []


class Slow:
    """A claude command that times out on its first n runs, then answers."""
    def __init__(self, n):
        self.n, self.runs = n, 0

    def __call__(self, args, **kw):
        self.runs += 1
        if self.runs <= self.n:
            raise llm.subprocess.TimeoutExpired(args, kw["timeout"])
        return OK


def test_claude_cli_retries_a_timeout(monkeypatch, tmp_path, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    slow = Slow(1)
    monkeypatch.setattr(llm.subprocess, "run", slow)
    message = llm.chat([{"role": "user", "content": "x"}], purpose="p")
    assert message["content"] == "ok" and message["calls"] == 2 and sleeps == [5.0]
    retry = [line for line in trace_lines(tmp_path) if line["step"] == "retry"]
    assert len(retry) == 1 and "timed out" in retry[0]["detail"]


def test_claude_cli_timeout_every_time_raises_runtime_error(monkeypatch, tmp_path, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    slow = Slow(99)
    monkeypatch.setattr(llm.subprocess, "run", slow)
    with pytest.raises(RuntimeError, match="timed out after 120 s"):  # callers already handle RuntimeError
        llm.chat([{"role": "user", "content": "x"}])
    assert slow.runs == 3 and sleeps == [5.0, 10.0]
    assert trace_lines(tmp_path)[-1]["error"] == "RuntimeError"


class Garbled:
    stdout, returncode, stderr = "Error: something went wrong <html>", 1, ""


@pytest.mark.parametrize("bad", [Garbled(), type("Listy", (), {"stdout": "[1]", "returncode": 0, "stderr": ""})()])
def test_claude_cli_retries_output_that_is_not_a_json_object(monkeypatch, sleeps, bad):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    replies = [bad, OK]
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: replies.pop(0))
    assert llm.chat([{"role": "user", "content": "x"}])["content"] == "ok"
    assert sleeps == [5.0]


def test_claude_cli_garbled_every_time_raises_runtime_error(monkeypatch, sleeps):
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: Garbled())
    with pytest.raises(RuntimeError, match="not JSON"):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(sleeps) == 2


# ---- retries: SubAPI timeouts and transport errors --------------------------------------

def flaky(*errors, then=None):
    """httpx.post that raises each error in turn, then returns `then`."""
    queue = list(errors)
    posts = []

    def post(*a, **k):
        posts.append(1)
        if queue:
            raise queue.pop(0)
        return then
    post.posts = posts
    return post


def test_subapi_retries_a_timeout_with_backoff(monkeypatch, tmp_path, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    post = flaky(httpx.ReadTimeout("slow"), httpx.RemoteProtocolError("dropped"), then=response(content="ok"))
    monkeypatch.setattr(llm.httpx, "post", post)
    message = llm.chat([{"role": "user", "content": "x"}], purpose="p")
    assert message["content"] == "ok" and message["calls"] == 3 and sleeps == [1.0, 2.0]
    retry = [line for line in trace_lines(tmp_path) if line["step"] == "retry"]
    assert [(r["attempt"], r["detail"], r["wait_s"]) for r in retry] == [
        (1, "ReadTimeout", 1.0), (2, "RemoteProtocolError", 2.0)]


def test_subapi_gives_up_on_timeouts_after_three_attempts(monkeypatch, tmp_path, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")  # a timeout is not a fallback case
    post = flaky(*[httpx.ReadTimeout("slow")] * 3)
    monkeypatch.setattr(llm.httpx, "post", post)
    with pytest.raises(httpx.ReadTimeout):
        llm.chat([{"role": "user", "content": "x"}])
    assert len(post.posts) == 3 and sleeps == [1.0, 2.0]
    assert trace_lines(tmp_path)[-1]["error"] == "ReadTimeout"


def test_subapi_timeout_ends_as_an_honest_stopped_run(monkeypatch, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm.httpx, "post", flaky(*[httpx.ReadTimeout("slow")] * 3))
    reply, _ = raw_loop.answer("Yesterday?", STATE, today=5)
    assert reply == raw_loop.STOPPED.format(elder="Amma")


def test_subapi_down_is_a_traced_fallback_not_an_error(monkeypatch, tmp_path, sleeps):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm, "_claude_cli", lambda: "/bin/claude")
    monkeypatch.setattr(llm.httpx, "post", flaky(httpx.ConnectError("refused")))
    monkeypatch.setattr(llm.subprocess, "run", lambda args, **kw: OK)
    assert llm.chat([{"role": "user", "content": "x"}], purpose="p")["content"] == "ok"
    first, answer = trace_lines(tmp_path)
    assert first["step"] == "fallback" and first["backend"] == "subapi" and first["fallback"] == "claude-cli"
    assert first["detail"] == "ConnectError" and "error" not in first
    assert answer["step"] == "llm" and answer["backend"] == "claude-cli"
    assert sleeps == []  # connection refused: no point waiting, hand over at once


def test_subapi_down_without_claude_command_is_still_an_error(monkeypatch, tmp_path):
    monkeypatch.setenv("LLM_BASE_URL", "http://gw/v1")
    monkeypatch.setattr(llm, "_claude_cli", lambda: None)
    monkeypatch.setattr(llm.httpx, "post", flaky(httpx.ConnectError("refused")))
    with pytest.raises(httpx.ConnectError):
        llm.chat([{"role": "user", "content": "x"}])
    line = trace_lines(tmp_path)[-1]
    assert line["step"] == "llm" and line["error"] == "ConnectError" and "fallback" not in line
