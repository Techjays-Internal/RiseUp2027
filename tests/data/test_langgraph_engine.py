import json

import httpx2 as httpx
import openai
from langchain_core.messages import AIMessage, HumanMessage

from standup_copilot.data.agents.langgraph_engine import NUDGE, LangGraphEngine
from standup_copilot.domain.repositories.agent_engine import AgentRequest
from standup_copilot.presentation import di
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
from tests.fakes import RecordingTracer, ScriptedChatModel


def _connection_error() -> openai.APIConnectionError:
    return openai.APIConnectionError(request=httpx.Request("POST", "http://gateway.test"))


def encode(script: list) -> list:
    out = []
    for n, step in enumerate(script):
        if isinstance(step, Fail):
            out.append(_connection_error())
        else:
            out.append(AIMessage(content="", tool_calls=[
                {"id": f"call_{n}", "name": step.name, "args": step.args}]))
    return out


class TestLangGraphEngine(AgentEngineContract):
    def make_engine(self, script):
        self.llm = ScriptedChatModel(encode(script))
        return LangGraphEngine(self.llm, model="test-model")

    def sent_messages(self):
        return self.llm.requests


def _run(replies: list, max_steps: int = 12):
    _, toolbox, validator = make_world()
    tracer = RecordingTracer()
    llm = ScriptedChatModel(replies)
    outcome = LangGraphEngine(llm, model="test-model").run(
        AgentRequest(TRANSCRIPT, MEETING_DATE, max_steps), toolbox, validator, tracer)
    return outcome, tracer, llm


def _invalid(call_id: str, name: str, args: str) -> AIMessage:
    return AIMessage(content="", invalid_tool_calls=[
        {"id": call_id, "name": name, "args": args, "error": None}])


def test_initial_messages_and_tools_bound():
    _, _, llm = _run(encode([submit()]))
    system, user = llm.requests[0]
    assert system["role"] == "system" and "submit_extraction" in system["content"]
    assert user == {"role": "user",
                    "content": f"Meeting date: 2026-12-01\n\nTranscript:\n{TRANSCRIPT}"}
    names = {t["function"]["name"] for t in llm.bound_tools}
    assert names == {"search_tracker", "list_open_items", "resolve_date", "submit_extraction"}


def test_invalid_tool_call_is_echoed_as_empty_object():
    outcome, _, llm = _run([_invalid("c1", "search_tracker", "{bad"), *encode([submit()])])
    assert outcome.error is None and outcome.steps == 2
    assistant, tool_msg = llm.requests[1][-2:]
    assert assistant["content"] == ""
    assert assistant["tool_calls"] == [{"type": "function", "id": "c1",
                                        "function": {"name": "search_tracker",
                                                     "arguments": "{}"}}]
    assert tool_msg["role"] == "tool" and tool_msg["tool_call_id"] == "c1"
    assert "not valid JSON" in tool_msg["content"]


def test_valid_calls_echoed_unchanged_alongside_invalid():
    reply = AIMessage(
        content="thinking out loud",
        tool_calls=[{"id": "c1", "name": "search_tracker", "args": {"query": "deploy"}}],
        invalid_tool_calls=[{"id": "c2", "name": "list_open_items", "args": "[1]",
                             "error": "not an object"}],
    )
    _, _, llm = _run([reply, *encode([submit()])])
    assistant = llm.requests[1][2]
    assert assistant["content"] == ""
    assert [(c["id"], c["function"]["name"], c["function"]["arguments"])
            for c in assistant["tool_calls"]] == [
        ("c1", "search_tracker", json.dumps({"query": "deploy"})),
        ("c2", "list_open_items", "{}"),
    ]
    results = {m["tool_call_id"]: m["content"] for m in llm.requests[1][3:]}
    assert json.loads(results["c1"])["items"][0]["id"] == 1
    assert "not valid JSON" in results["c2"]


def test_invalid_submit_counts_toward_limit():
    outcome, tracer, _ = _run([_invalid("c1", "submit_extraction", "{bad"),
                               _invalid("c2", "submit_extraction", "{bad")])
    assert outcome.extraction is None
    assert outcome.error.startswith("submit validation failed")
    assert "not valid JSON" in outcome.error
    assert outcome.steps == 2
    assert [e["kind"] for e in tracer.entries if e["kind"] == "submit"] == ["submit", "submit"]


def test_multiple_tool_calls_run_in_order_submit_last():
    reply = AIMessage(content="", tool_calls=[
        {"id": "c1", "name": "submit_extraction", "args": submit(action_item()).args},
        {"id": "c2", "name": "search_tracker", "args": {"query": "login"}},
        {"id": "c3", "name": "resolve_date",
         "args": {"phrase": "Friday", "meeting_date": "2026-12-01"}},
    ])
    outcome, tracer, _ = _run([reply])
    assert outcome.error is None and outcome.steps == 1
    assert [(e["kind"], e["name"]) for e in tracer.entries] == [
        ("model", "test-model"), ("tool", "search_tracker"),
        ("tool", "resolve_date"), ("submit", "submit_extraction")]


def test_no_action_gets_nudge():
    outcome, _, llm = _run([AIMessage(content="Here is a summary in prose."),
                            *encode([submit()])])
    assert outcome.error is None and outcome.steps == 2
    assert llm.requests[1][-2] == {"role": "assistant",
                                   "content": "Here is a summary in prose."}
    assert llm.requests[1][-1] == {"role": "user", "content": NUDGE}


def test_prose_only_until_max_steps():
    outcome, _, llm = _run([AIMessage(content="prose")] * 3, max_steps=3)
    assert outcome.error == "max_steps reached" and outcome.steps == 3
    assert len(llm.requests) == 3


def test_non_aimessage_reply_is_model_error():
    outcome, tracer, _ = _run([HumanMessage("not an assistant reply")])
    assert outcome.extraction is None
    assert outcome.error.startswith("model error: ")
    assert outcome.steps == 1
    assert [e["kind"] for e in tracer.entries] == ["error"]


def test_model_exception_after_a_tool_round_keeps_step_count():
    outcome, tracer, _ = _run([*encode([Call("list_open_items")]), ValueError("bad shape")])
    assert outcome.error == "model error: ValueError: bad shape"
    assert outcome.steps == 2
    assert tracer.entries[-1]["kind"] == "error"
    assert tracer.entries[-1]["error"] == "ValueError: bad shape"


def test_trace_logs_last_message_as_dict():
    _, tracer, _ = _run([AIMessage(content="prose"), *encode([submit()])])
    first, second = [e for e in tracer.entries if e["kind"] == "model"]
    assert first["input"]["n_messages"] == 2
    assert first["input"]["last_message"] == {
        "role": "user", "content": f"Meeting date: 2026-12-01\n\nTranscript:\n{TRANSCRIPT}"}
    assert second["input"]["last_message"] == {"role": "user", "content": NUDGE}


def test_model_call_logged_with_usage_and_latency():
    reply = AIMessage(content="", tool_calls=[
        {"id": "c", "name": "submit_extraction", "args": submit().args}],
        usage_metadata={"input_tokens": 123, "output_tokens": 45, "total_tokens": 168})
    _, tracer, _ = _run([reply])
    model = [e for e in tracer.entries if e["kind"] == "model"][0]
    assert (model["tokens_in"], model["tokens_out"]) == (123, 45)
    assert isinstance(model["latency_ms"], int)
    assert model["output"]["tool_calls"][0]["name"] == "submit_extraction"


def test_never_raises_when_binding_tools_fails():
    class Exploding(ScriptedChatModel):
        def bind_tools(self, tools, **kw):
            raise RuntimeError("cannot bind")

    _, toolbox, validator = make_world()
    outcome = LangGraphEngine(Exploding([]), model="m").run(
        AgentRequest(TRANSCRIPT, MEETING_DATE), toolbox, validator, RecordingTracer())
    assert outcome.extraction is None and outcome.steps == 0
    assert outcome.error == "graph error: RuntimeError: cannot bind"


def test_di_has_langgraph_engine(monkeypatch):
    monkeypatch.setenv("OPENAI_BASE_URL", "http://127.0.0.1:1/v1")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "env-model")
    engine = di.ENGINES["langgraph"](None)
    assert isinstance(engine, LangGraphEngine)
    assert engine._model == "env-model"
    override = di.ENGINES["langgraph"]("other-model")
    assert override._model == "other-model"
    assert override._chat_model.model_name == "other-model"


# --- final fix wave: outage vs genuine model error ------------------------------

import pytest  # noqa: E402

from tests.data.model_failures import CASES, IDS  # noqa: E402


@pytest.mark.parametrize("_name, make, prefix", CASES, ids=IDS)
def test_model_failures_classified(_name, make, prefix):
    outcome, tracer, _ = _run([make()])
    assert outcome.extraction is None
    assert outcome.error.startswith(prefix + ": ")
    assert [e["kind"] for e in tracer.entries] == ["error"]


def test_stops_cleanly_at_the_cost_cap():
    from standup_copilot.domain.entities.pricing import Pricing
    _, toolbox, validator = make_world()
    tracer = RecordingTracer(Pricing(in_per_mtok=100_000, out_per_mtok=0))
    usage = {"input_tokens": 10, "output_tokens": 0, "total_tokens": 10}
    replies = [AIMessage(content="prose", usage_metadata=usage)] * 5
    llm = ScriptedChatModel(replies)
    outcome = LangGraphEngine(llm, model="m", max_cost_usd=1.5).run(
        AgentRequest(TRANSCRIPT, MEETING_DATE, 12), toolbox, validator, tracer)
    assert outcome.error == "cost budget reached: $2.0000 of $1.5000"
    assert len(llm.requests) == 2
