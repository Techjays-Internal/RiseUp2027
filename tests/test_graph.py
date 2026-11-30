import pytest
from langchain_core.messages import AIMessage, SystemMessage, ToolMessage

from pepsight.agent import graph
from pepsight.tools.results import ToolResult


def ai(content="", tool_calls=None, invalid=None, finish="stop", tokens=(100, 20)):
    return AIMessage(
        content=content,
        tool_calls=tool_calls or [],
        invalid_tool_calls=invalid or [],
        response_metadata={"finish_reason": "tool_calls" if tool_calls else finish},
        usage_metadata={
            "input_tokens": tokens[0],
            "output_tokens": tokens[1],
            "total_tokens": sum(tokens),
        },
    )


def call(call_id, name, args=None):
    return {"id": call_id, "name": name, "args": args or {}, "type": "tool_call"}


class FakeChatModel:
    def __init__(self, responses):
        self._responses = iter(responses)
        self.requests = []
        self.bound_tools = None

    def bind_tools(self, tools):
        self.bound_tools = tools
        return self

    def invoke(self, messages):
        self.requests.append(list(messages))
        return next(self._responses)


@pytest.fixture
def tool_calls(monkeypatch):
    calls = []

    def fake_execute(conn, name, tool_input):
        calls.append((name, tool_input))
        return ToolResult(f"result of {name}")

    monkeypatch.setattr(graph, "execute_tool", fake_execute)
    return calls


def run(llm, **kwargs):
    return graph.run_agent("q", llm, conn=None, **kwargs)


def test_answers_directly_without_tools(tool_calls):
    llm = FakeChatModel([ai("**42 practices.**")])

    result = run(llm)

    assert result.outcome == "answered"
    assert result.answer == "**42 practices.**"
    assert tool_calls == []


def test_binds_all_three_tools_and_sends_system_prompt(tool_calls):
    llm = FakeChatModel([ai("ok")])

    run(llm)

    names = {t["function"]["name"] for t in llm.bound_tools}
    assert names == {"list_tables", "run_query", "get_business_glossary"}
    assert isinstance(llm.requests[0][0], SystemMessage)


def test_runs_tools_and_feeds_results_back(tool_calls):
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "list_tables")]),
            ai(tool_calls=[call("t2", "run_query", {"sql": "SELECT 1"})]),
            ai("Answer: 1"),
        ]
    )

    result = run(llm)

    assert result.outcome == "answered"
    assert tool_calls == [("list_tables", {}), ("run_query", {"sql": "SELECT 1"})]
    tool_message = llm.requests[1][-1]
    assert isinstance(tool_message, ToolMessage)
    assert tool_message.tool_call_id == "t1"
    assert tool_message.content == "result of list_tables"


def test_parallel_tool_calls_each_get_a_result(tool_calls):
    llm = FakeChatModel(
        [
            ai(
                tool_calls=[
                    call("a", "run_query", {"sql": "SELECT 1"}),
                    call("b", "run_query", {"sql": "SELECT 2"}),
                ]
            ),
            ai("done"),
        ]
    )

    run(llm)

    tool_messages = llm.requests[1][-2:]
    assert [m.tool_call_id for m in tool_messages] == ["a", "b"]


def test_invalid_tool_arguments_return_error_to_model(tool_calls):
    invalid = [{"id": "t1", "name": "run_query", "args": "{bad", "error": "x"}]
    llm = FakeChatModel([ai(invalid=invalid), ai("retried")])

    result = run(llm)

    assert tool_calls == []
    error_message = llm.requests[1][-1]
    assert error_message.tool_call_id == "t1"
    assert error_message.content.startswith("ERROR: Arguments were not valid JSON")
    assert result.trace.steps[1].details["is_error"] is True


def test_tool_errors_are_prefixed_for_the_model(monkeypatch):
    monkeypatch.setattr(
        graph, "execute_tool", lambda conn, name, args: ToolResult("boom", is_error=True)
    )
    llm = FakeChatModel([ai(tool_calls=[call("t1", "run_query", {"sql": "x"})]), ai("ok")])

    run(llm)

    assert llm.requests[1][-1].content == "ERROR: boom"


def test_stops_at_max_steps_without_running_last_tools(tool_calls):
    looping = [ai(tool_calls=[call(f"t{i}", "list_tables")]) for i in range(10)]
    llm = FakeChatModel(looping)

    result = run(llm, max_steps=3)

    assert result.outcome == "max_steps"
    assert len(llm.requests) == 3
    assert len(tool_calls) == 2


@pytest.mark.parametrize(
    "finish, outcome",
    [("length", "truncated"), ("content_filter", "refused")],
)
def test_non_answer_finish_reasons_are_reported(tool_calls, finish, outcome):
    llm = FakeChatModel([ai("partial", finish=finish)])

    assert run(llm).outcome == outcome


def test_trace_records_every_step_with_tokens(tool_calls):
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "list_tables")], tokens=(50, 20)),
            ai("ok", tokens=(70, 5)),
        ]
    )

    trace = run(llm, model_name="claude/opus").trace

    assert [s.kind for s in trace.steps] == ["model_call", "tool_call", "model_call"]
    assert trace.totals["input_tokens"] == 120
    assert trace.totals["output_tokens"] == 25
    assert trace.steps[1].details["name"] == "list_tables"
    assert trace.model == "claude/opus"
    assert trace.outcome == "answered"
