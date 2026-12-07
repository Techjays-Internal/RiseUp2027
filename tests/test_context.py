from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from pepsight.agent import graph
from pepsight.harness.context import UNANSWERED_NOTE, prepare_context
from pepsight.harness.memory import new_thread_id, open_memory


def call(call_id, name="run_query"):
    return {"id": call_id, "name": name, "args": {}, "type": "tool_call"}


def tool_turn(call_id, content, name="run_query"):
    return [
        AIMessage("", tool_calls=[call(call_id, name)]),
        ToolMessage(content, tool_call_id=call_id),
    ]


def test_short_run_is_sent_unchanged():
    messages = [HumanMessage("q"), *tool_turn("a", "x" * 500)]

    prepared = prepare_context(messages)

    assert prepared.trimmed == 0
    assert prepared.messages == messages


def test_tool_results_from_earlier_turns_are_stubbed():
    messages = [
        HumanMessage("first"),
        *tool_turn("a", "x" * 5000),
        AIMessage("**11.**"),
        HumanMessage("follow-up"),
    ]

    prepared = prepare_context(messages)

    assert prepared.trimmed == 1
    assert prepared.messages[2].content.startswith("[Trimmed to save context: 5000")
    assert prepared.messages[2].tool_call_id == "a"
    assert prepared.messages[3].content == "**11.**"
    assert messages[2].content == "x" * 5000


def test_long_run_trims_oldest_results_first_and_keeps_recent():
    messages = [HumanMessage("q")]
    for index in range(6):
        messages += tool_turn(f"c{index}", "x" * 1000)

    prepared = prepare_context(messages, max_tool_chars=4000, keep_recent=2)

    contents = [m.content for m in prepared.messages if isinstance(m, ToolMessage)]
    assert contents[0].startswith("[Trimmed")
    assert contents[1].startswith("[Trimmed")
    assert contents[-2:] == ["x" * 1000, "x" * 1000]
    assert sum(len(c) for c in contents) <= 4000


def test_glossary_is_never_trimmed_in_the_current_turn():
    messages = [HumanMessage("q"), *tool_turn("g", "g" * 3000, "get_business_glossary")]
    for index in range(4):
        messages += tool_turn(f"c{index}", "x" * 1000)

    prepared = prepare_context(messages, max_tool_chars=2000, keep_recent=1)

    assert prepared.messages[2].content == "g" * 3000


def test_unanswered_tool_calls_get_a_stub_result():
    messages = [
        HumanMessage("q"),
        AIMessage("", tool_calls=[call("late")]),
        HumanMessage("follow-up"),
    ]

    prepared = prepare_context(messages)

    stub = prepared.messages[2]
    assert isinstance(stub, ToolMessage)
    assert stub.tool_call_id == "late"
    assert stub.content == UNANSWERED_NOTE


def test_memory_survives_closing_and_reopening(tmp_path, monkeypatch):
    monkeypatch.setattr(graph, "execute_tool", lambda conn, name, args: None)
    path = tmp_path / "memory.sqlite"
    thread = new_thread_id()

    class Model:
        def __init__(self, answers):
            self.answers = iter(answers)
            self.requests = []

        def bind_tools(self, tools):
            return self

        def invoke(self, messages):
            self.requests.append(messages)
            return AIMessage(next(self.answers), response_metadata={"finish_reason": "stop"})

    with open_memory(path) as memory:
        graph.run_agent("first", Model(["one"]), None, checkpointer=memory, thread_id=thread)
    second = Model(["two"])
    with open_memory(path) as memory:
        graph.run_agent("second", second, None, checkpointer=memory, thread_id=thread)

    assert [m.content for m in second.requests[0][1:]] == ["first", "one", "second"]
