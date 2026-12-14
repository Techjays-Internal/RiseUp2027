import httpx
import openai
import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import InMemorySaver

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
    looping = [
        ai(tool_calls=[call(f"t{i}", "run_query", {"sql": f"SELECT {i}"})]) for i in range(10)
    ]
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


class FlakyChatModel(FakeChatModel):
    def __init__(self, responses, failures):
        super().__init__(responses)
        self.failures = failures

    def invoke(self, messages):
        if self.failures:
            self.failures -= 1
            raise openai.APIConnectionError(request=httpx.Request("POST", "http://x"))
        return super().invoke(messages)


def test_model_call_is_retried_after_a_connection_error(tool_calls):
    llm = FlakyChatModel([ai("**42 practices.**")], failures=2)

    result = run(llm, sleep=lambda seconds: None)

    assert result.outcome == "answered"
    assert result.trace.steps[0].details["retries"] == 2


def test_unreachable_model_ends_the_run_cleanly(tool_calls):
    llm = FlakyChatModel([], failures=10)

    result = run(llm, sleep=lambda seconds: None)

    assert result.outcome == "model_error"
    assert "could not be reached after 3 attempts" in result.answer
    assert [s.kind for s in result.trace.steps] == ["model_error"]
    assert result.trace.steps[0].details["retries"] == 2


def test_trace_records_cost_per_step_and_total(tool_calls, monkeypatch):
    monkeypatch.setenv("PEPSIGHT_PRICE_INPUT_PER_MTOK", "4")
    monkeypatch.setenv("PEPSIGHT_PRICE_OUTPUT_PER_MTOK", "20")
    llm = FakeChatModel([ai("ok", tokens=(1_000_000, 100_000))])

    trace = run(llm).trace

    assert trace.steps[0].details["cost_usd"] == pytest.approx(6.0)
    assert trace.totals["cost_usd"] == pytest.approx(6.0)
    assert trace.to_dict()["pricing"] == {"input_per_mtok": 4.0, "output_per_mtok": 20.0}


def test_repeated_call_is_not_run_and_the_model_is_warned(tool_calls):
    query = {"sql": "SELECT 1"}
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "run_query", query)]),
            ai(tool_calls=[call("t2", "run_query", query)]),
            ai("**1.**"),
        ]
    )

    result = run(llm)

    assert result.outcome == "answered"
    assert tool_calls == [("run_query", query)]
    warning = llm.requests[2][-1]
    assert warning.content.startswith("ERROR: Not run: you already made this exact call")
    assert result.trace.steps[3].details["repeated"] is True


def test_second_repeat_ends_the_run_as_looped(tool_calls):
    llm = FakeChatModel(
        [ai(tool_calls=[call(f"t{i}", "list_tables")]) for i in range(5)] + [ai("never")]
    )

    result = run(llm)

    assert result.outcome == "looped"
    assert "repeating the same tool call" in result.answer
    assert len(tool_calls) == 1
    assert len(llm.requests) == 3


def test_same_tool_with_different_arguments_is_not_a_loop(tool_calls):
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "run_query", {"sql": "SELECT 1"})]),
            ai(tool_calls=[call("t2", "run_query", {"sql": "SELECT 2"})]),
            ai("done"),
        ]
    )

    assert run(llm).outcome == "answered"
    assert len(tool_calls) == 2


def test_cost_cap_stops_the_run_before_more_tools(tool_calls):
    expensive = (100_000, 1_000)
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "list_tables")], tokens=expensive),
            ai(tool_calls=[call("t2", "run_query", {"sql": "SELECT 1"})], tokens=expensive),
            ai("never"),
        ]
    )

    result = run(llm, max_cost_usd=0.5)

    assert result.outcome == "budget"
    assert "cost cap of $0.50" in result.answer
    assert tool_calls == [("list_tables", {})]


def test_cost_cap_does_not_cut_off_a_final_answer(tool_calls):
    llm = FakeChatModel([ai("**42.**", tokens=(1_000_000, 0))])

    result = run(llm, max_cost_usd=0.01)

    assert result.outcome == "answered"


def test_follow_up_question_sees_the_earlier_turn(tool_calls):
    memory = InMemorySaver()
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "run_query", {"sql": "SELECT 11"})]),
            ai("**11 practices are on Pro.**"),
            ai("**7 practices are on Plus.**"),
        ]
    )

    first = run(llm, checkpointer=memory, thread_id="abc")
    second = graph.run_agent("And Plus?", llm, None, checkpointer=memory, thread_id="abc")

    assert first.trace.thread_id == "abc"
    assert second.answer == "**7 practices are on Plus.**"
    sent = llm.requests[2]
    assert [type(m).__name__ for m in sent] == [
        "SystemMessage",
        "HumanMessage",
        "AIMessage",
        "ToolMessage",
        "AIMessage",
        "HumanMessage",
    ]
    assert sent[2].tool_calls[0]["args"] == {"sql": "SELECT 11"}


def test_each_turn_has_its_own_limits_and_loop_memory(tool_calls):
    memory = InMemorySaver()
    same = {"sql": "SELECT 1"}
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "run_query", same)]),
            ai("first"),
            ai(tool_calls=[call("t2", "run_query", same)]),
            ai("second"),
        ]
    )

    run(llm, checkpointer=memory, thread_id="t")
    result = graph.run_agent("again", llm, None, checkpointer=memory, thread_id="t")

    assert result.outcome == "answered"
    assert len(tool_calls) == 2
    assert result.trace.totals["model_calls"] == 2


def test_follow_up_after_a_stopped_run_still_works(tool_calls):
    memory = InMemorySaver()
    llm = FakeChatModel(
        [
            ai(tool_calls=[call("t1", "run_query", {"sql": "SELECT 1"})]),
            ai("**ok**"),
        ]
    )

    first = run(llm, max_steps=1, checkpointer=memory, thread_id="s")
    second = graph.run_agent("try again", llm, None, checkpointer=memory, thread_id="s")

    assert first.outcome == "max_steps"
    assert second.outcome == "answered"
    sent = llm.requests[1]
    assert isinstance(sent[3], ToolMessage)
    assert sent[3].tool_call_id == "t1"
    assert isinstance(sent[4], HumanMessage)


def test_without_memory_each_question_starts_fresh(tool_calls):
    llm = FakeChatModel([ai("one"), ai("two")])

    run(llm)
    run(llm)

    assert len(llm.requests[1]) == 2


def test_literal_backslash_n_in_a_one_line_answer_becomes_real_line_breaks():
    message = AIMessage("**13 failed.**\\n\\nHow: counted rows.")
    assert graph._text_of(message) == "**13 failed.**\n\nHow: counted rows."


def test_answers_with_real_line_breaks_are_left_alone():
    text = "**13 failed.**\n\n```sql\nSELECT E'a\\nb'\n```"
    assert graph._text_of(AIMessage(text)) == text
