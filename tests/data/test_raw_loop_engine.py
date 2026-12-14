import json
from types import SimpleNamespace

import httpx2 as httpx
import openai
from pydantic import BaseModel

from standup_copilot.data.agents.raw_loop_engine import NUDGE, RawLoopEngine
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.domain.usecases.submission_validator import SUBMIT_TOOL_NAME
from standup_copilot.domain.usecases.toolbox import Toolbox
from standup_copilot.domain.usecases.tools import SearchTrackerTool, Tool
from tests.contracts.agent_engine_contract import (
    MEETING_DATE,
    TRANSCRIPT,
    AgentEngineContract,
    Call,
    Fail,
    action_item,
    make_world,
    submit,
)
from tests.fakes import RecordingTracer, ScriptedLLM, fake_response, fake_tool_call

FORBIDDEN = {"temperature", "top_p", "max_tokens", "max_completion_tokens",
             "stop", "seed", "response_format"}


def _connection_error() -> openai.APIConnectionError:
    return openai.APIConnectionError(request=httpx.Request("POST", "http://gateway.test"))


def encode_native(script: list) -> list:
    out = []
    for n, step in enumerate(script):
        if isinstance(step, Fail):
            out.append(_connection_error())
        else:
            out.append(fake_response(tool_calls=[fake_tool_call(f"call_{n}", step.name, step.args)]))
    return out


def encode_text(script: list) -> list:
    out = []
    for step in script:
        if isinstance(step, Fail):
            out.append(_connection_error())
        else:
            body = json.dumps({"tool": step.name, "args": step.args})
            out.append(fake_response(content=f"Working on it.\n```json\n{body}\n```"))
    return out


class TestRawLoopEngineNative(AgentEngineContract):
    def make_engine(self, script):
        self.llm = ScriptedLLM(encode_native(script))
        return RawLoopEngine(self.llm, model="test-model", tool_mode="native")

    def sent_messages(self):
        return [r["messages"] for r in self.llm.requests]


class TestRawLoopEngineText(AgentEngineContract):
    def make_engine(self, script):
        self.llm = ScriptedLLM(encode_text(script))
        return RawLoopEngine(self.llm, model="test-model", tool_mode="text")

    def sent_messages(self):
        return [r["messages"] for r in self.llm.requests]


def _run(llm, tool_mode="native", max_steps=12):
    _, toolbox, validator = make_world()
    tracer = RecordingTracer()
    engine = RawLoopEngine(llm, model="test-model", tool_mode=tool_mode)
    outcome = engine.run(AgentRequest(TRANSCRIPT, MEETING_DATE, max_steps), toolbox,
                         validator, tracer)
    return outcome, tracer


def test_initial_messages_and_model():
    llm = ScriptedLLM(encode_native([submit()]))
    _run(llm)
    req = llm.requests[0]
    assert req["model"] == "test-model"
    system, user = req["messages"]
    assert system["role"] == "system" and "submit_extraction" in system["content"]
    assert user == {"role": "user",
                    "content": f"Meeting date: 2026-12-01\n\nTranscript:\n{TRANSCRIPT}"}


def test_native_mode_sends_tools():
    llm = ScriptedLLM(encode_native([submit()]))
    _run(llm)
    names = {t["function"]["name"] for t in llm.requests[0]["tools"]}
    assert names == {"search_tracker", "list_open_items", "resolve_date", "submit_extraction"}


def test_text_mode_sends_no_tools():
    llm = ScriptedLLM(encode_text([Call("list_open_items"), submit()]))
    outcome, _ = _run(llm, tool_mode="text")
    assert outcome.error is None
    assert all("tools" not in r and "tool_choice" not in r for r in llm.requests)
    assert "exactly one JSON object" in llm.requests[0]["messages"][0]["content"]


def test_requests_have_no_forbidden_params():
    for mode, enc in (("native", encode_native), ("text", encode_text)):
        llm = ScriptedLLM(enc([Call("list_open_items"), submit()]))
        _run(llm, tool_mode=mode)
        for req in llm.requests:
            assert not FORBIDDEN & req.keys(), (mode, req.keys())


def test_native_assistant_turn_is_minimal_plain_dict():
    llm = ScriptedLLM([
        fake_response(content=None,
                      tool_calls=[fake_tool_call("call_a", "search_tracker", {"query": "deploy"})]),
        fake_response(tool_calls=[fake_tool_call("call_b", "submit_extraction",
                                                 submit().args)]),
    ])
    _run(llm)
    assistant, tool_msg = llm.requests[1]["messages"][2:4]
    assert type(assistant) is dict
    assert assistant == {
        "role": "assistant",
        "content": "",
        "tool_calls": [{"id": "call_a", "type": "function",
                        "function": {"name": "search_tracker",
                                     "arguments": json.dumps({"query": "deploy"})}}],
    }
    assert type(assistant["tool_calls"][0]) is dict
    assert set(tool_msg) == {"role", "tool_call_id", "content"}
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "call_a"
    assert json.loads(tool_msg["content"])["items"][0]["id"] == 1


def test_native_multiple_tool_calls_run_in_order_submit_last():
    llm = ScriptedLLM([fake_response(tool_calls=[
        fake_tool_call("c1", "submit_extraction", submit(action_item()).args),
        fake_tool_call("c2", "search_tracker", {"query": "login"}),
        fake_tool_call("c3", "resolve_date", {"phrase": "Friday",
                                              "meeting_date": "2026-12-01"}),
    ])])
    outcome, tracer = _run(llm)
    assert outcome.error is None and outcome.steps == 1
    kinds = [(e["kind"], e["name"]) for e in tracer.entries]
    assert kinds == [("model", "test-model"), ("tool", "search_tracker"),
                     ("tool", "resolve_date"), ("submit", "submit_extraction")]


def test_failed_submit_errors_returned_joined_as_tool_result():
    bad = action_item(source_quote="invented", status="update", tracker_id=99)
    llm = ScriptedLLM(encode_native([submit(bad), submit()]))
    _run(llm)
    last = llm.requests[1]["messages"][-1]
    assert last["role"] == "tool" and last["tool_call_id"] == "call_0"
    assert last["content"] == ("item 0: source_quote not found in transcript; "
                               "item 0: tracker_id 99 does not exist")


def test_text_mode_tool_result_is_user_message():
    llm = ScriptedLLM(encode_text([Call("list_open_items"), submit()]))
    _run(llm, tool_mode="text")
    msgs = llm.requests[1]["messages"]
    assert msgs[2]["role"] == "assistant" and set(msgs[2]) == {"role", "content"}
    assert msgs[3]["role"] == "user"
    assert msgs[3]["content"].startswith("TOOL RESULT list_open_items: {")


def test_bare_extraction_object_in_text_mode_is_a_submit():
    content = json.dumps(submit().args)
    llm = ScriptedLLM([fake_response(content=content)])
    outcome, _ = _run(llm, tool_mode="text")
    assert outcome.error is None and outcome.extraction.items == []


def test_native_mode_falls_back_to_parsing_content():
    llm = ScriptedLLM([fake_response(content=json.dumps({"tool": "submit_extraction",
                                                         "args": submit().args}))])
    outcome, _ = _run(llm)
    assert outcome.error is None and outcome.extraction is not None


def test_no_action_gets_nudge():
    llm = ScriptedLLM([fake_response(content="Here is a summary in prose."),
                       *encode_native([submit()])])
    outcome, _ = _run(llm)
    assert outcome.error is None and outcome.steps == 2
    msgs = llm.requests[1]["messages"]
    assert msgs[-2] == {"role": "assistant", "content": "Here is a summary in prose."}
    assert msgs[-1] == {"role": "user", "content": "Call submit_extraction with your result."}


def test_invalid_json_arguments_are_reported_not_raised():
    llm = ScriptedLLM([fake_response(tool_calls=[fake_tool_call("c1", "search_tracker", "{bad")]),
                       *encode_native([submit()])])
    outcome, _ = _run(llm)
    assert outcome.error is None
    assistant, tool_msg = llm.requests[1]["messages"][-2:]
    assert "error" in json.loads(tool_msg["content"])
    echoed = assistant["tool_calls"][0]["function"]["arguments"]
    assert echoed == "{}" and isinstance(json.loads(echoed), dict)


def test_non_object_json_arguments_echoed_as_empty_object():
    llm = ScriptedLLM([fake_response(tool_calls=[fake_tool_call("c1", "list_open_items", "[1]"),
                                                 fake_tool_call("c2", "list_open_items", "")]),
                       *encode_native([submit()])])
    _run(llm)
    assistant = llm.requests[1]["messages"][2]
    assert [c["function"]["arguments"] for c in assistant["tool_calls"]] == ["{}", "{}"]


def test_text_prompt_lists_toolbox_tools_including_new_tool():
    class EchoArgs(BaseModel):
        word: str

    class EchoTool(Tool):
        name = "echo_word"
        description = "Echo a word back (test-only tool)."
        args_model = EchoArgs

        def run(self, args):
            return {"word": args.word}

    repo, _, validator = make_world()
    toolbox = Toolbox([SearchTrackerTool(repo), EchoTool()])
    llm = ScriptedLLM(encode_text([Call("echo_word", {"word": "hi"}), submit()]))
    outcome = RawLoopEngine(llm, model="m", tool_mode="text").run(
        AgentRequest(TRANSCRIPT, MEETING_DATE), toolbox, validator, RecordingTracer())
    assert outcome.error is None
    system = llm.requests[0]["messages"][0]["content"]
    assert "echo_word" in system and "Echo a word back (test-only tool)." in system
    assert '"word"' in system and "search_tracker" in system
    assert "submit_extraction" in system
    assert llm.requests[1]["messages"][-1]["content"] == 'TOOL RESULT echo_word: {"word": "hi"}'


def test_tool_call_missing_function_is_clean_error():
    broken_call = SimpleNamespace(id="c1", type="function")  # no .function
    llm = ScriptedLLM([fake_response(tool_calls=[broken_call])])
    outcome, tracer = _run(llm)
    assert outcome.extraction is None
    assert outcome.error.startswith("model error: ")
    assert [e["kind"] for e in tracer.entries] == ["error"]


def test_non_string_content_is_clean_error():
    outcome, _ = _run(ScriptedLLM([fake_response(content=[{"type": "text"}])]))
    assert outcome.error.startswith("model error: ")


def test_response_validation_error_is_clean_error():
    req = httpx.Request("POST", "http://g")
    err = openai.APIResponseValidationError(response=httpx.Response(200, request=req), body=None)
    outcome, tracer = _run(ScriptedLLM([err]))
    assert outcome.extraction is None
    assert outcome.error.startswith("model error: ")
    assert any(e["kind"] == "error" for e in tracer.entries)


def test_nudge_built_from_submit_tool_name():
    assert SUBMIT_TOOL_NAME in NUDGE


def test_model_call_logged_with_usage_and_latency():
    llm = ScriptedLLM([fake_response(tool_calls=[fake_tool_call("c", "submit_extraction",
                                                                submit().args)],
                                     tokens_in=123, tokens_out=45)])
    _, tracer = _run(llm)
    model = [e for e in tracer.entries if e["kind"] == "model"][0]
    assert (model["tokens_in"], model["tokens_out"]) == (123, 45)
    assert isinstance(model["latency_ms"], int)


def test_status_error_returns_model_unavailable():
    err = openai.APIStatusError(
        "boom", response=httpx.Response(502, request=httpx.Request("POST", "http://g")),
        body=None)
    outcome, tracer = _run(ScriptedLLM([err]))
    assert outcome.error.startswith("model unavailable: ")
    assert "boom" in outcome.error
    errors = [e for e in tracer.entries if e["kind"] == "error"]
    assert len(errors) == 1 and errors[0]["error"]


def test_respects_custom_max_steps():
    outcome, _ = _run(ScriptedLLM(encode_native([Call("list_open_items")] * 3)), max_steps=3)
    assert outcome.error == "max_steps reached" and outcome.steps == 3


def test_mapper_is_injectable():
    seen = []

    def mapper(toolbox, validator):
        seen.append(True)
        return [{"type": "function", "function": {"name": "x", "parameters": {}}}]

    llm = ScriptedLLM(encode_native([submit()]))
    _, toolbox, validator = make_world()
    RawLoopEngine(llm, model="m", tool_mode="native", mapper=mapper).run(
        AgentRequest(TRANSCRIPT, MEETING_DATE), toolbox, validator, RecordingTracer())
    assert seen and llm.requests[0]["tools"][0]["function"]["name"] == "x"


# --- final fix wave: outage vs genuine model error ------------------------------

import pytest  # noqa: E402

from tests.data.model_failures import CASES, IDS  # noqa: E402


@pytest.mark.parametrize("_name, make, prefix", CASES, ids=IDS)
def test_model_failures_classified(_name, make, prefix):
    outcome, tracer = _run(ScriptedLLM([make()]))
    assert outcome.extraction is None
    assert outcome.error.startswith(prefix + ": ")
    assert [e["kind"] for e in tracer.entries] == ["error"]


def test_stops_cleanly_at_the_cost_cap():
    from standup_copilot.domain.entities.pricing import Pricing
    from tests.fakes import RecordingTracer
    _, toolbox, validator = make_world()
    tracer = RecordingTracer(Pricing(in_per_mtok=100_000, out_per_mtok=0))  # $1 per call
    llm = ScriptedLLM(encode_native([Call("list_open_items")] * 5))
    engine = RawLoopEngine(llm, model="m", tool_mode="native", max_cost_usd=1.5)
    outcome = engine.run(AgentRequest(TRANSCRIPT, MEETING_DATE, 12), toolbox, validator, tracer)
    assert outcome.error == "cost budget reached: $2.0000 of $1.5000"
    assert outcome.extraction is None and len(llm.requests) == 2


def test_a_transient_gateway_error_is_retried_and_the_run_succeeds(monkeypatch):
    from standup_copilot.data.agents import retry
    monkeypatch.setattr(retry, "BACKOFF_SECONDS", (0.0,))
    err = openai.APIStatusError(
        "provider_timeout", response=httpx.Response(504, request=httpx.Request("POST", "http://g")),
        body=None)
    outcome, tracer = _run(ScriptedLLM([err, *encode_native([submit()])]))
    assert outcome.error is None and outcome.extraction is not None
    assert [e["error"][:9] for e in tracer.entries if e["kind"] == "error"] == ["retry 1/1"]
